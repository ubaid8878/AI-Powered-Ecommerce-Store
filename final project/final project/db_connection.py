import os
from pymongo import MongoClient

MONGO_URI = "mongodb+srv://subhansandhu312_db_user:16102005@cluster0.gmixoj2.mongodb.net/"
DB_NAME = "Project"

try:
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    
    # Expose collections
    users_col = db["users"]
    products_col = db["products"]
    carts_col = db["carts"]
    orders_col = db["orders"]
    chat_col = db["chat_history"]
except Exception as e:
    print(f"Error connecting to MongoDB: {e}")
    client = None
    db = None
    users_col = None
    products_col = None
    carts_col = None
    orders_col = None
    chat_col = None

def get_db():
    return db

def check_connection():
    if client is None:
        return False
    try:
        client.admin.command('ping')
        return True
    except Exception:
        return False
