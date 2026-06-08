import os
import uuid
import datetime
from django.shortcuts import render, redirect
from django.http import JsonResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.hashers import make_password, check_password

# Import database collections
from db_connection import users_col, products_col, carts_col, orders_col, chat_col
from ai_helper import generate_structured_search, get_chatbot_response

IMAGE_DIR = "D:/Subhan/IST/4th semester/Advance DB Lab/Project/Project files/final project/images"
STATIC_IMAGE_DIR = "D:/Subhan/IST/4th semester/Advance DB Lab/Project/Project files/final project/static/images"

def format_product(prod):
    if not prod:
        return None
    prod = dict(prod)
    img_path = prod.get("image", "")
    # Normalize separators and split to extract filename
    filename = img_path.replace("\\", "/").split("/")[-1]
    # Check if image actually exists in static folder, fallback to default if empty
    prod["image_url"] = f"/static/images/{filename}" if filename else "/static/images/default.jpg"
    prod["id"] = str(prod["_id"])
    return prod

def get_current_user(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return users_col.find_one({"_id": user_id})

# 1. Landing Page (Public)
def landing_page(request):
    featured_products = []
    # Grab 4 products as featured
    for p in products_col.find().limit(4):
        featured_products.append(format_product(p))
    
    context = {
        "featured_products": featured_products,
        "is_logged_in": "user_id" in request.session,
        "username": request.session.get("username")
    }
    return render(request, "landing.html", context)

# 2. Login & Sign Up (Combined)
def auth_view(request):
    if "user_id" in request.session:
        return redirect("dashboard")
        
    error = None
    success = None
    
    if request.method == "POST":
        action = request.POST.get("action")
        
        if action == "signup":
            username = request.POST.get("username", "").strip()
            email = request.POST.get("email", "").strip()
            password = request.POST.get("password")
            
            if not username or not email or not password:
                error = "Please fill in all fields."
            elif users_col.find_one({"username": username}):
                error = "Username already exists."
            elif users_col.find_one({"email": email}):
                error = "Email already registered."
            else:
                user_id = str(uuid.uuid4())
                hashed_pw = make_password(password)
                
                new_user = {
                    "_id": user_id,
                    "username": username,
                    "email": email,
                    "password": hashed_pw
                }
                users_col.insert_one(new_user)
                
                # Auto log in
                request.session["user_id"] = user_id
                request.session["username"] = username
                return redirect("dashboard")
                
        elif action == "login":
            login_id = request.POST.get("login_id", "").strip() # username or email
            password = request.POST.get("password")
            
            # Find user
            user = users_col.find_one({
                "$or": [{"username": login_id}, {"email": login_id}]
            })
            
            if user and check_password(password, user["password"]):
                request.session["user_id"] = user["_id"]
                request.session["username"] = user["username"]
                return redirect("dashboard")
            else:
                error = "Invalid username/email or password."
                
    return render(request, "login.html", {"error": error, "success": success})

def logout_view(request):
    request.session.flush()
    return redirect("landing_page")

# 3. Dashboard Page
def dashboard_view(request):
    if "user_id" not in request.session:
        return redirect("auth_view")
        
    user = get_current_user(request)
    if not user:
        return redirect("auth_view")
        
    # Get all products
    all_products = []
    for p in products_col.find():
        all_products.append(format_product(p))
        
    # Get categories for listing
    categories = sorted(list(set(p.get("category", "") for p in all_products if p.get("category"))))
    
    # Get user's cart count
    cart = carts_col.find_one({"user_id": user["_id"]})
    cart_count = sum(item.get("quantity", 0) for item in cart.get("items", [])) if cart else 0

    context = {
        "user": user,
        "products": all_products,
        "categories": categories,
        "cart_count": cart_count,
        "is_logged_in": True,
        "username": user["username"]
    }
    return render(request, "dashboard.html", context)

# 4. Product Details
def product_detail_view(request, product_id):
    product = products_col.find_one({"_id": product_id})
    if not product:
        raise Http404("Product not found")
        
    formatted = format_product(product)
    
    # Simple recommendation: get 3 other items in same category
    recommendations = []
    for p in products_col.find({"category": product.get("category"), "_id": {"$ne": product_id}}).limit(3):
        recommendations.append(format_product(p))
        
    user = get_current_user(request)
    cart_count = 0
    if user:
        cart = carts_col.find_one({"user_id": user["_id"]})
        cart_count = sum(item.get("quantity", 0) for item in cart.get("items", [])) if cart else 0
        
    context = {
        "product": formatted,
        "recommendations": recommendations,
        "cart_count": cart_count,
        "is_logged_in": user is not None,
        "username": user["username"] if user else None
    }
    return render(request, "product_detail.html", context)

# 5. Profile Page (Cart, Orders, Seller Products)
def profile_view(request):
    if "user_id" not in request.session:
        return redirect("auth_view")
        
    user = get_current_user(request)
    if not user:
        return redirect("auth_view")
        
    error = request.session.pop("checkout_error", None)
    success = request.session.pop("checkout_success", None)

    
    # Handle seller action: adding a product
    if request.method == "POST" and "add_product" in request.POST:
        title = request.POST.get("title", "").strip()
        price = request.POST.get("price", "").strip()
        category = request.POST.get("category", "").strip().lower()
        description = request.POST.get("description", "").strip()
        stock = request.POST.get("stock", "").strip()
        tags_raw = request.POST.get("tags", "").strip()
        
        if not title or not price or not category or not description or not stock:
            error = "Please fill in all required fields."
        else:
            try:
                price_val = float(price)
                stock_val = int(stock)
                tags = [t.strip().lower() for t in tags_raw.split(",") if t.strip()]
                
                # Image processing
                image_db_path = ""
                if "image" in request.FILES:
                    img = request.FILES["image"]
                    ext = os.path.splitext(img.name)[1]
                    filename = f"prod_{uuid.uuid4().hex}{ext}"
                    
                    # Ensure dirs exist
                    os.makedirs(IMAGE_DIR, exist_ok=True)
                    os.makedirs(STATIC_IMAGE_DIR, exist_ok=True)
                    
                    # Save path in DB matches user's format:
                    image_db_path = f"D:/Subhan/IST/4th semester/Advance DB Lab/Project/Project files/final project/images/{filename}"
                    
                    # Write to both directories for double safety
                    for target_dir in [IMAGE_DIR, STATIC_IMAGE_DIR]:
                        with open(os.path.join(target_dir, filename), "wb+") as f:
                            for chunk in img.chunks():
                                f.write(chunk)
                
                prod_id = f"prod_{uuid.uuid4().hex[:8]}"
                new_product = {
                    "_id": prod_id,
                    "title": title,
                    "description": description,
                    "price": price_val,
                    "category": category,
                    "stock": stock_val,
                    "seller_id": user["username"], # link to current seller
                    "image": image_db_path,
                    "rating": 5.0,
                    "review_count": 1,
                    "tags": tags,
                    "ai_summary": f"Freshly listed {title} under {category} category."
                }
                products_col.insert_one(new_product)
                success = "Product added successfully!"
            except ValueError:
                error = "Price must be a number and Stock must be an integer."
            except Exception as e:
                error = f"Error listing product: {e}"

    # Load Cart details
    cart_items = []
    cart_total = 0
    cart = carts_col.find_one({"user_id": user["_id"]})
    if cart and cart.get("items"):
        for item in cart["items"]:
            prod = products_col.find_one({"_id": item["product_id"]})
            if prod:
                fmt_prod = format_product(prod)
                qty = item["quantity"]
                subtotal = fmt_prod["price"] * qty
                cart_items.append({
                    "product": fmt_prod,
                    "quantity": qty,
                    "subtotal": subtotal
                })
                cart_total += subtotal
                
    # Load Orders
    user_orders = []
    for order in orders_col.find({"user_id": user["_id"]}):
        # Format the items in the order
        fmt_items = []
        for item in order.get("items", []):
            prod = products_col.find_one({"_id": item["product_id"]})
            fmt_items.append({
                "title": prod.get("title") if prod else "Unknown Product",
                "quantity": item.get("quantity", 0),
                "price": item.get("price", 0)
            })
        order["formatted_items"] = fmt_items
        order["id_str"] = str(order["_id"])
        user_orders.append(order)
        
    # Load Seller's own products
    seller_products = []
    for p in products_col.find({"seller_id": user["username"]}):
         seller_products.append(format_product(p))

    context = {
        "user": user,
        "cart_items": cart_items,
        "cart_total": cart_total,
        "orders": user_orders,
        "seller_products": seller_products,
        "error": error,
        "success": success,
        "is_logged_in": True,
        "username": user["username"]
    }
    return render(request, "profile.html", context)

# --- Cart API/Views ---
def cart_add(request, product_id):
    if "user_id" not in request.session:
        return redirect("auth_view")
    
    user_id = request.session["user_id"]
    
    # Check product stock
    product = products_col.find_one({"_id": product_id})
    if not product or product.get("stock", 0) <= 0:
        return redirect("dashboard")
        
    # Get or create cart
    cart = carts_col.find_one({"user_id": user_id})
    if not cart:
        cart = {"user_id": user_id, "items": []}
        carts_col.insert_one(cart)
        
    # Check if item in cart
    items = cart.get("items", [])
    found = False
    for item in items:
        if item["product_id"] == product_id:
            # Check stock limit
            if item["quantity"] < product.get("stock", 0):
                item["quantity"] += 1
            found = True
            break
            
    if not found:
        items.append({"product_id": product_id, "quantity": 1})
        
    carts_col.update_one({"user_id": user_id}, {"$set": {"items": items}})
    return redirect("profile")

def cart_update(request, product_id):
    if "user_id" not in request.session:
        return redirect("auth_view")
        
    if request.method == "POST":
        qty = int(request.POST.get("quantity", 1))
        user_id = request.session["user_id"]
        
        # Verify stock
        product = products_col.find_one({"_id": product_id})
        if product and qty > 0:
            stock = product.get("stock", 0)
            target_qty = min(qty, stock)
            
            carts_col.update_one(
                {"user_id": user_id, "items.product_id": product_id},
                {"$set": {"items.$.quantity": target_qty}}
            )
    return redirect("profile")

def cart_remove(request, product_id):
    if "user_id" not in request.session:
        return redirect("auth_view")
        
    user_id = request.session["user_id"]
    carts_col.update_one(
        {"user_id": user_id},
        {"$pull": {"items": {"product_id": product_id}}}
    )
    return redirect("profile")

import time

def acquire_product_lock(product_id, timeout=5, session=None):
    """Acquires a pessimistic lock on the product in MongoDB by checking and setting 'locked' field."""
    start_time = time.time()
    while time.time() - start_time < timeout:
        # Atomically set locked=True only if it is not already true
        result = products_col.find_one_and_update(
            {"_id": product_id, "locked": {"$ne": True}},
            {"$set": {"locked": True}},
            session=session
        )
        if result:
            return True
        time.sleep(0.1)
    return False

def release_product_lock(product_id, session=None):
    """Releases the pessimistic lock on a product."""
    products_col.update_one(
        {"_id": product_id},
        {"$set": {"locked": False}},
        session=session
    )

def cart_checkout(request):
    if "user_id" not in request.session:
        return redirect("auth_view")
        
    user_id = request.session["user_id"]
    from db_connection import client
    
    if not client:
        request.session["checkout_error"] = "Database connection error."
        return redirect("profile")
        
    # Attempt to execute checkout inside a MongoDB ACID transaction session
    try:
        with client.start_session() as session:
            with session.start_transaction():
                cart = carts_col.find_one({"user_id": user_id}, session=session)
                if not cart or not cart.get("items"):
                    return redirect("profile")
                    
                order_items = []
                total_price = 0
                acquired_locks = []
                
                try:
                    # 1. Acquire Pessimistic Locks on all products in the cart (within the session context)
                    for item in cart["items"]:
                        prod_id = item["product_id"]
                        if acquire_product_lock(prod_id, session=session):
                            acquired_locks.append(prod_id)
                        else:
                            raise Exception("Server is busy checking out these items. Please try again.")
                            
                    # 2. Process stock verification and deduction safely (within the session context)
                    for item in cart["items"]:
                        prod_id = item["product_id"]
                        qty = item["quantity"]
                        
                        prod = products_col.find_one({"_id": prod_id}, session=session)
                        if prod:
                            stock_avail = prod.get("stock", 0)
                            if stock_avail >= qty:
                                new_stock = stock_avail - qty
                                products_col.update_one({"_id": prod_id}, {"$set": {"stock": new_stock}}, session=session)
                                
                                price = prod.get("price", 0)
                                order_items.append({
                                    "product_id": prod_id,
                                    "quantity": qty,
                                    "price": price
                                })
                                total_price += price * qty
                            else:
                                raise Exception(f"Failed to checkout: '{prod.get('title')}' only has {stock_avail} in stock, but you requested {qty}.")
                        else:
                            raise Exception(f"Product with ID {prod_id} no longer exists in our catalog.")
                            
                    if order_items:
                        # 3. Create Order document (within the session context)
                        order_id = f"ord_{uuid.uuid4().hex[:12]}"
                        new_order = {
                            "_id": order_id,
                            "user_id": user_id,
                            "items": order_items,
                            "total_price": total_price,
                            "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "status": "Completed"
                        }
                        orders_col.insert_one(new_order, session=session)
                        
                        # Clear Cart (within the session context)
                        carts_col.update_one({"user_id": user_id}, {"$set": {"items": []}}, session=session)
                        request.session["checkout_success"] = "Your checkout was completed successfully!"
                        
                except Exception as e:
                    # Abort transaction and rollback all stock changes on failure
                    session.abort_transaction()
                    request.session["checkout_error"] = str(e)
                    
                finally:
                    # 4. Release all acquired locks (within the session context)
                    for locked_id in acquired_locks:
                        release_product_lock(locked_id, session=session)
                        
    except Exception as trans_err:
        # Fallback to standard pessimistic lock execution if MongoDB server is standalone
        # (standalone databases do not support transactions/sessions)
        print(f"Transaction session error (falling back to standard locking): {trans_err}")
        cart = carts_col.find_one({"user_id": user_id})
        if not cart or not cart.get("items"):
            return redirect("profile")
            
        order_items = []
        total_price = 0
        acquired_locks = []
        
        try:
            for item in cart["items"]:
                prod_id = item["product_id"]
                if acquire_product_lock(prod_id):
                    acquired_locks.append(prod_id)
                else:
                    raise Exception("Server is busy checking out these items. Please try again.")
                    
            for item in cart["items"]:
                prod_id = item["product_id"]
                qty = item["quantity"]
                
                prod = products_col.find_one({"_id": prod_id})
                if prod:
                    stock_avail = prod.get("stock", 0)
                    if stock_avail >= qty:
                        new_stock = stock_avail - qty
                        products_col.update_one({"_id": prod_id}, {"$set": {"stock": new_stock}})
                        
                        price = prod.get("price", 0)
                        order_items.append({
                            "product_id": prod_id,
                            "quantity": qty,
                            "price": price
                        })
                        total_price += price * qty
                    else:
                        raise Exception(f"Failed to checkout: '{prod.get('title')}' only has {stock_avail} in stock, but you requested {qty}.")
                else:
                    raise Exception(f"Product with ID {prod_id} no longer exists in our catalog.")
                    
            if order_items:
                order_id = f"ord_{uuid.uuid4().hex[:12]}"
                new_order = {
                    "_id": order_id,
                    "user_id": user_id,
                    "items": order_items,
                    "total_price": total_price,
                    "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": "Completed"
                }
                orders_col.insert_one(new_order)
                carts_col.update_one({"user_id": user_id}, {"$set": {"items": []}})
                request.session["checkout_success"] = "Your checkout was completed successfully!"
                
        except Exception as e:
            request.session["checkout_error"] = str(e)
            
        finally:
            for locked_id in acquired_locks:
                release_product_lock(locked_id)
                
    return redirect("profile")



# --- AI APIs (AJAX endpoints) ---

@csrf_exempt
def api_chat(request):
    if "user_id" not in request.session:
        return JsonResponse({"error": "Unauthorized"}, status=401)
        
    if request.method == "POST":
        import json
        data = json.loads(request.body)
        user_message = data.get("message", "").strip()
        
        if not user_message:
            return JsonResponse({"error": "Message is empty"}, status=400)
            
        user_id = request.session["user_id"]
        
        # Get/create history from MongoDB
        chat_doc = chat_col.find_one({"user_id": user_id})
        if not chat_doc:
            chat_doc = {"user_id": user_id, "messages": []}
            chat_col.insert_one(chat_doc)
            
        messages = chat_doc.get("messages", [])
        
        # Fetch products catalog
        products = list(products_col.find())
        
        # Call AI helper
        assistant_reply = get_chatbot_response(user_message, messages, products)
        
        # Append and save to history
        timestamp = datetime.datetime.now().isoformat()
        messages.append({"sender": "user", "text": user_message, "timestamp": timestamp})
        messages.append({"sender": "ai", "text": assistant_reply, "timestamp": timestamp})
        
        chat_col.update_one({"user_id": user_id}, {"$set": {"messages": messages}})
        
        return JsonResponse({
            "reply": assistant_reply,
            "history": messages
        })
        
    # GET: return existing history
    user_id = request.session.get("user_id")
    chat_doc = chat_col.find_one({"user_id": user_id})
    history = chat_doc.get("messages", []) if chat_doc else []
    return JsonResponse({"history": history})

@csrf_exempt
def api_search(request):
    search_query = request.GET.get("q", "").strip()
    if not search_query:
        return JsonResponse({"products": []})
        
    # Get structured search criteria from LLM
    criteria = generate_structured_search(search_query)
    
    # Build MongoDB query based on criteria
    mongo_query = {}
    
    # 1. Category filter
    if criteria.get("category"):
        mongo_query["category"] = criteria["category"]
        
    # 2. Price filter
    price_filter = {}
    if criteria.get("max_price") is not None:
        price_filter["$lte"] = criteria["max_price"]
    if criteria.get("min_price") is not None:
        price_filter["$gte"] = criteria["min_price"]
    if price_filter:
        mongo_query["price"] = price_filter
        
    # 3. Keyword / regex text match
    keywords = criteria.get("keywords", [])
    if keywords:
        # Build $or filters for matching text fields
        or_clauses = []
        for kw in keywords:
            # Match keywords in title, description, or tags
            or_clauses.append({"title": {"$regex": kw, "$options": "i"}})
            or_clauses.append({"description": {"$regex": kw, "$options": "i"}})
            or_clauses.append({"tags": {"$regex": kw, "$options": "i"}})
        
        if or_clauses:
            # Combine with existing fields if category or price was set
            if "$or" in mongo_query:
                mongo_query["$and"] = [{"$or": mongo_query["$or"]}, {"$or": or_clauses}]
            else:
                mongo_query["$or"] = or_clauses
                
    # If query is completely empty, default to broad search on search string
    if not mongo_query:
        mongo_query = {"$or": [
            {"title": {"$regex": search_query, "$options": "i"}},
            {"description": {"$regex": search_query, "$options": "i"}},
            {"category": {"$regex": search_query, "$options": "i"}}
        ]}
        
    results = []
    for p in products_col.find(mongo_query):
        results.append(format_product(p))
        
    # Fallback to general search if structured search yields zero results
    if not results and criteria.get("category"):
        fallback_query = {"$or": [
            {"title": {"$regex": search_query, "$options": "i"}},
            {"description": {"$regex": search_query, "$options": "i"}}
        ]}
        for p in products_col.find(fallback_query):
            results.append(format_product(p))
            
    return JsonResponse({
        "products": results,
        "criteria": criteria # Include structured criteria for transparency/debugging
    })

@csrf_exempt
def api_chat_clear(request):
    if "user_id" not in request.session:
        return JsonResponse({"error": "Unauthorized"}, status=401)
        
    if request.method == "POST":
        user_id = request.session["user_id"]
        chat_col.update_one({"user_id": user_id}, {"$set": {"messages": []}})
        return JsonResponse({"success": True})
        
    return JsonResponse({"error": "Invalid method"}, status=400)

