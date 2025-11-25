import os
import json
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime, timedelta
from pathlib import Path
import sys
# Database URL
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ecommerce.db")

# Create engine and session
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


# Database Models

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String, unique=True, index=True)
    name = Column(String)
    email = Column(String)
    
    orders = relationship("Order", back_populates="user")


class Order(Base):
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True)
    order_id = Column(String, unique=True, index=True)
    user_id = Column(String, ForeignKey("users.user_id"))
    product_name = Column(String)
    order_date = Column(Date)
    delivery_date = Column(Date, nullable=True)
    status = Column(String)
    price = Column(Float)
    
    user = relationship("User", back_populates="orders")


class Inventory(Base):
    __tablename__ = "inventory"
    
    id = Column(Integer, primary_key=True)
    product_id = Column(String, unique=True, index=True)
    product_name = Column(String)
    category = Column(String)
    price = Column(Float)
    stock_quantity = Column(Integer)
    warehouse_location = Column(String)


# ------------------------------
# READ Functions
# ------------------------------

def log(message):
    """Log to stderr so it doesn't interfere with MCP protocol"""
    print(message, file=sys.stderr, flush=True)

def get_user_orders(user_id: str):
    """Get all orders for a specific user"""
    db = SessionLocal()
    try:
        orders = db.query(Order).filter(Order.user_id == user_id).all()
        return orders
    finally:
        db.close()


def get_order_by_id(order_id: str):
    """Get a specific order by order ID"""
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.order_id == order_id).first()
        return order
    finally:
        db.close()


def search_orders_by_status(user_id: str, status: str):
    """Search orders by user and status"""
    db = SessionLocal()
    try:
        orders = db.query(Order).filter(
            Order.user_id == user_id,
            Order.status == status
        ).all()
        return orders
    finally:
        db.close()


# ------------------------------
# Inventory Functions
# ------------------------------

def search_products(query: str = None, category: str = None, max_price: float = None, in_stock_only: bool = False):
    """Search products in inventory"""
    db = SessionLocal()
    try:
        q = db.query(Inventory)
        
        if query:
            q = q.filter(Inventory.product_name.ilike(f"%{query}%"))
        if category:
            q = q.filter(Inventory.category.ilike(f"%{category}%"))
        if max_price:
            q = q.filter(Inventory.price <= max_price)
        if in_stock_only:
            q = q.filter(Inventory.stock_quantity > 0)
        
        products = q.all()
        return products
    finally:
        db.close()


def get_product_by_id(product_id: str):
    """Get product details by ID"""
    db = SessionLocal()
    try:
        product = db.query(Inventory).filter(Inventory.product_id == product_id).first()
        return product
    finally:
        db.close()


def check_stock(product_id: str):
    """Check stock availability for a product"""
    db = SessionLocal()
    try:
        product = db.query(Inventory).filter(Inventory.product_id == product_id).first()
        if product:
            return {
                "product_id": product.product_id,
                "product_name": product.product_name,
                "stock": product.stock_quantity,
                "available": product.stock_quantity > 0,
                "warehouse": product.warehouse_location
            }
        return None
    finally:
        db.close()


# ------------------------------
# Order Action Functions
# ------------------------------

def cancel_order(order_id: str, reason: str = None):
    """Cancel an order"""
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.order_id == order_id).first()
        
        if not order:
            return {"success": False, "message": f"Order {order_id} not found"}
        
        if order.status not in ["processing", "shipped"]:
            return {"success": False, "message": f"Cannot cancel order with status: {order.status}"}
        
        order.status = "cancelled"
        db.commit()
        
        return {
            "success": True,
            "message": f"Order {order_id} cancelled successfully",
            "order_id": order_id,
            "product": order.product_name,
            "refund_amount": order.price
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "message": f"Error cancelling order: {str(e)}"}
    finally:
        db.close()


def initiate_refund(order_id: str):
    """Initiate refund for an order"""
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.order_id == order_id).first()
        
        if not order:
            return {"success": False, "message": f"Order {order_id} not found"}
        
        if order.status not in ["delivered", "cancelled"]:
            return {"success": False, "message": f"Cannot refund order with status: {order.status}"}
        
        order.status = "refund_initiated"
        db.commit()
        
        return {
            "success": True,
            "message": f"Refund initiated for order {order_id}",
            "order_id": order_id,
            "product": order.product_name,
            "refund_amount": order.price,
            "estimated_days": "3-5 business days"
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "message": f"Error initiating refund: {str(e)}"}
    finally:
        db.close()


def complete_refund(order_id: str):
    """Mark refund as completed"""
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.order_id == order_id).first()
        
        if not order:
            return {"success": False, "message": f"Order {order_id} not found"}
        
        if order.status != "refund_initiated":
            return {"success": False, "message": f"Order is not in refund_initiated status"}
        
        order.status = "refunded"
        db.commit()
        
        return {
            "success": True,
            "message": f"Refund completed for order {order_id}",
            "order_id": order_id,
            "refund_amount": order.price
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "message": f"Error completing refund: {str(e)}"}
    finally:
        db.close()


# ------------------------------
# Database Initialization
# ------------------------------

def load_from_json():
    """Load data from JSON file"""
    json_file = Path(__file__).parent / "ecommerce_data.json"
    
    if not json_file.exists():
        log(f"⚠️  JSON file not found: {json_file}")
        log(f"⚠️  Creating database with no data.")
        return None
    
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        log(f"✅ JSON file loaded: {json_file.name}")
        return data
    except Exception as e:
        log(f"❌ Error reading JSON file: {e}")
        return None


def init_database():
    """Create tables and load data from JSON file"""
    log("\n" + "="*60)
    log("🔄 Initializing Database")
    log("="*60)
    
    # Create tables
    Base.metadata.create_all(bind=engine)
    log("✅ Tables created")
    
    db = SessionLocal()
    
    try:
        # Check if data already exists
        existing_users = db.query(User).count()
        if existing_users > 0:
            log(f"⚠️  Database already has {existing_users} users - skipping initialization")
            return
        
        # Load data from JSON
        data = load_from_json()
        
        if not data:
            log("⚠️  No JSON data to load - database will be empty")
            return
        
        log(f"\n📂 Loading data from JSON...")
        
        # Add users
        users_data = data.get('users', [])
        if not users_data:
            log("⚠️  No users in JSON file")
            return
            
        users = []
        for user_data in users_data:
            user = User(
                user_id=user_data['user_id'],
                name=user_data['name'],
                email=user_data['email']
            )
            users.append(user)
        
        db.add_all(users)
        db.flush()  # Flush to DB so we can add orders
        log(f"   ✅ Loaded {len(users)} users")
        
        # Add orders
        orders_data = data.get('orders', [])
        if orders_data:
            orders = []
            for order_data in orders_data:
                try:
                    # Parse dates
                    order_date = datetime.strptime(order_data['order_date'], '%Y-%m-%d').date()
                    delivery_date = None
                    if order_data.get('delivery_date'):
                        delivery_date = datetime.strptime(order_data['delivery_date'], '%Y-%m-%d').date()
                    
                    order = Order(
                        order_id=order_data['order_id'],
                        user_id=order_data['user_id'],
                        product_name=order_data['product_name'],
                        order_date=order_date,
                        delivery_date=delivery_date,
                        status=order_data['status'],
                        price=order_data['price']
                    )
                    orders.append(order)
                except Exception as e:
                    log(f"   ⚠️  Error loading order {order_data.get('order_id')}: {e}")
            
            db.add_all(orders)
            log(f"   ✅ Loaded {len(orders)} orders")
        
        # Add inventory
        inventory_data = data.get('inventory', [])
        if inventory_data:
            inventory = []
            for inv_data in inventory_data:
                try:
                    product = Inventory(
                        product_id=inv_data['product_id'],
                        product_name=inv_data['product_name'],
                        category=inv_data['category'],
                        price=inv_data['price'],
                        stock_quantity=inv_data['stock_quantity'],
                        warehouse_location=inv_data['warehouse_location']
                    )
                    inventory.append(product)
                except Exception as e:
                    log(f"   ⚠️  Error loading product {inv_data.get('product_id')}: {e}")
            
            db.add_all(inventory)
            log(f"   ✅ Loaded {len(inventory)} products")
        
        # Commit all changes
        db.commit()
        
        log(f"\n🎉 Database initialized successfully!")
        log(f"   📊 Total: {len(users)} users, {len(orders)} orders, {len(inventory)} products")
        log("="*60 + "\n")
        
    except Exception as e:
        log(f"\n❌ Error during database initialization: {e}")
        db.rollback()
    finally:
        db.close()


# Initialize database when module is imported
init_database()