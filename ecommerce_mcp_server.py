"""
E-Commerce MCP Server
Handles all database operations: orders, inventory, and order actions
IMPORTANT: No print() to stdout - it breaks MCP stdio communication
"""

import asyncio
import sys
from mcp.server import Server
from mcp.types import Tool, TextContent
import mcp.server.stdio

# Import database functions
from database import (
    get_user_orders,
    get_order_by_id,
    search_orders_by_status,
    search_products,
    get_product_by_id,
    check_stock,
    cancel_order,
    initiate_refund,
    complete_refund
)

# Use stderr for logging (stdout is for MCP protocol)
def log(message):
    """Log to stderr so it doesn't interfere with MCP protocol"""
    print(message, file=sys.stderr, flush=True)

app = Server("ecommerce-database")

@app.list_tools()
async def list_tools() -> list[Tool]:
    """List all available database tools"""
    return [
        # ORDER QUERY TOOLS
        Tool(
            name="get_user_orders",
            description="Get all orders for a specific user. Use when user asks 'my orders' or 'order history'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_id": {
                        "type": "string",
                        "description": "The user's ID (e.g., '123')"
                    }
                },
                "required": ["user_id"]
            }
        ),
        Tool(
            name="get_order_status",
            description="Look up a specific order by order ID. Use when user asks about a specific order number.",
            inputSchema={
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID (e.g., 'ORD-001')"
                    }
                },
                "required": ["order_id"]
            }
        ),
        Tool(
            name="search_orders_by_status",
            description="Search orders by status (processing, shipped, delivered, cancelled, refund_initiated, refunded).",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_id": {
                        "type": "string",
                        "description": "User ID"
                    },
                    "status": {
                        "type": "string",
                        "description": "Order status to filter by",
                        "enum": ["processing", "shipped", "delivered", "cancelled", "refund_initiated", "refunded"]
                    }
                },
                "required": ["user_id", "status"]
            }
        ),
        
        # INVENTORY TOOLS
        Tool(
            name="search_products",
            description="Search products in inventory by name, category, or price. Use when user asks 'do you have X' or 'show me products'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search term (product name or keyword)"
                    },
                    "category": {
                        "type": "string",
                        "description": "Filter by category (Electronics, Clothing, Accessories, Footwear)"
                    },
                    "max_price": {
                        "type": "number",
                        "description": "Maximum price filter"
                    },
                    "in_stock_only": {
                        "type": "boolean",
                        "description": "Only show products in stock",
                        "default": False
                    }
                }
            }
        ),
        Tool(
            name="get_product_details",
            description="Get detailed information about a specific product by product ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "product_id": {
                        "type": "string",
                        "description": "Product ID (e.g., 'PROD-001')"
                    }
                },
                "required": ["product_id"]
            }
        ),
        Tool(
            name="check_product_stock",
            description="Check if a product is in stock and get warehouse location.",
            inputSchema={
                "type": "object",
                "properties": {
                    "product_id": {
                        "type": "string",
                        "description": "Product ID to check"
                    }
                },
                "required": ["product_id"]
            }
        ),
        
        # ORDER ACTION TOOLS
        Tool(
            name="cancel_order",
            description="Cancel an order. Only works for orders in 'processing' or 'shipped' status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Order ID to cancel"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Reason for cancellation (optional)"
                    }
                },
                "required": ["order_id"]
            }
        ),
        Tool(
            name="initiate_refund",
            description="Initiate a refund for an order. Only works for 'delivered' or 'cancelled' orders.",
            inputSchema={
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Order ID to refund"
                    }
                },
                "required": ["order_id"]
            }
        ),
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Handle all tool calls"""
    
    if name == "get_user_orders":
        return await handle_get_user_orders(arguments)
    elif name == "get_order_status":
        return await handle_get_order_status(arguments)
    elif name == "search_orders_by_status":
        return await handle_search_orders_by_status(arguments)
    elif name == "search_products":
        return await handle_search_products(arguments)
    elif name == "get_product_details":
        return await handle_get_product_details(arguments)
    elif name == "check_product_stock":
        return await handle_check_stock(arguments)
    elif name == "cancel_order":
        return await handle_cancel_order(arguments)
    elif name == "initiate_refund":
        return await handle_initiate_refund(arguments)
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


# ORDER QUERY HANDLERS
async def handle_get_user_orders(args: dict) -> list[TextContent]:
    """Get all orders for a user"""
    user_id = args["user_id"]
    log(f" [MCP] Getting orders for user: {user_id}")
    
    orders = get_user_orders(user_id)
    
    if not orders:
        return [TextContent(type="text", text=f"No orders found for user {user_id}")]
    
    result = f"Found {len(orders)} order(s) for user {user_id}:\n\n"
    for order in orders:
        result += f" Order {order.order_id}: {order.product_name}\n"
        result += f"   Status: {order.status}\n"
        result += f"   Ordered: {order.order_date}\n"
        if order.delivery_date:
            result += f"   Delivery: {order.delivery_date}\n"
        result += f"   Price: ${order.price}\n\n"
    
    log(f" [MCP] Found {len(orders)} orders")
    return [TextContent(type="text", text=result)]


async def handle_get_order_status(args: dict) -> list[TextContent]:
    """Get specific order details"""
    order_id = args["order_id"]
    log(f" [MCP] Looking up order: {order_id}")
    
    order = get_order_by_id(order_id)
    
    if not order:
        return [TextContent(type="text", text=f"Order {order_id} not found")]
    
    result = f"Order {order.order_id}\n\n"
    result += f"Product: {order.product_name}\n"
    result += f"Status: {order.status}\n"
    result += f"Order Date: {order.order_date}\n"
    if order.delivery_date:
        result += f"Delivery Date: {order.delivery_date}\n"
    result += f"Price: ${order.price}\n"
    result += f"Customer: User {order.user_id}"
    
    log(f"✅ [MCP] Order found: {order.status}")
    return [TextContent(type="text", text=result)]


async def handle_search_orders_by_status(args: dict) -> list[TextContent]:
    """Search orders by status"""
    user_id = args["user_id"]
    status = args["status"]
    log(f"🔍 [MCP] Searching {status} orders for user: {user_id}")
    
    orders = search_orders_by_status(user_id, status)
    
    if not orders:
        return [TextContent(type="text", text=f"No {status} orders found for user {user_id}")]
    
    result = f"Found {len(orders)} {status} order(s):\n\n"
    for order in orders:
        result += f"• {order.product_name} (Order {order.order_id})\n"
        if order.delivery_date:
            result += f"  Delivery: {order.delivery_date}\n"
    
    log(f"✅ [MCP] Found {len(orders)} {status} orders")
    return [TextContent(type="text", text=result)]


# INVENTORY HANDLERS
async def handle_search_products(args: dict) -> list[TextContent]:
    """Search products in inventory"""
    query = args.get("query")
    category = args.get("category")
    max_price = args.get("max_price")
    in_stock_only = args.get("in_stock_only", False)
    
    log(f"🔍 [MCP] Searching products: query={query}, category={category}, max_price={max_price}")
    
    products = search_products(query, category, max_price, in_stock_only)
    
    if not products:
        return [TextContent(type="text", text="No products found matching your criteria")]
    
    result = f"Found {len(products)} product(s):\n\n"
    for product in products:
        stock_status = f"{product.stock_quantity} in stock" if product.stock_quantity > 0 else "❌ Out of stock"
        result += f"🛍️ {product.product_name}\n"
        result += f"   ID: {product.product_id} | Category: {product.category}\n"
        result += f"   Price: ${product.price} | Stock: {stock_status}\n"
        result += f"   Warehouse: {product.warehouse_location}\n\n"
    
    log(f"✅ [MCP] Found {len(products)} products")
    return [TextContent(type="text", text=result)]


async def handle_get_product_details(args: dict) -> list[TextContent]:
    """Get detailed product information"""
    product_id = args["product_id"]
    log(f"🔍 [MCP] Getting product details: {product_id}")
    
    product = get_product_by_id(product_id)
    
    if not product:
        return [TextContent(type="text", text=f"Product {product_id} not found")]
    
    stock_status = "✅ In Stock" if product.stock_quantity > 0 else "❌ Out of Stock"
    
    result = f"🛍️ Product Details\n\n"
    result += f"Name: {product.product_name}\n"
    result += f"ID: {product.product_id}\n"
    result += f"Category: {product.category}\n"
    result += f"Price: ${product.price}\n"
    result += f"Stock: {product.stock_quantity} units\n"
    result += f"Status: {stock_status}\n"
    result += f"Warehouse: {product.warehouse_location}"
    
    log(f"✅ [MCP] Product found")
    return [TextContent(type="text", text=result)]


async def handle_check_stock(args: dict) -> list[TextContent]:
    """Check product stock availability"""
    product_id = args["product_id"]
    log(f"🔍 [MCP] Checking stock: {product_id}")
    
    stock_info = check_stock(product_id)
    
    if not stock_info:
        return [TextContent(type="text", text=f"Product {product_id} not found")]
    
    if stock_info["available"]:
        result = f"✅ {stock_info['product_name']} is IN STOCK\n\n"
        result += f"Available: {stock_info['stock']} units\n"
        result += f"Warehouse: {stock_info['warehouse']}"
    else:
        result = f"❌ {stock_info['product_name']} is OUT OF STOCK"
    
    log(f"✅ [MCP] Stock checked")
    return [TextContent(type="text", text=result)]


# ORDER ACTION HANDLERS
async def handle_cancel_order(args: dict) -> list[TextContent]:
    """Cancel an order"""
    order_id = args["order_id"]
    reason = args.get("reason", "Customer request")
    
    log(f"🚫 [MCP] Cancelling order: {order_id}")
    
    result_dict = cancel_order(order_id, reason)
    
    if result_dict["success"]:
        result = f" {result_dict['message']}\n\n"
        result += f"Order: {result_dict['order_id']}\n"
        result += f"Product: {result_dict['product']}\n"
        result += f"Refund Amount: ${result_dict['refund_amount']}\n"
        result += f"Refund will be processed in 3-5 business days."
        log(f" [MCP] Order cancelled successfully")
    else:
        result = f"❌ {result_dict['message']}"
        log(f"❌ [MCP] Cancellation failed")
    
    return [TextContent(type="text", text=result)]


async def handle_initiate_refund(args: dict) -> list[TextContent]:
    """Initiate refund for an order"""
    order_id = args["order_id"]
    
    log(f" [MCP] Initiating refund: {order_id}")
    
    result_dict = initiate_refund(order_id)
    
    if result_dict["success"]:
        result = f"✅ {result_dict['message']}\n\n"
        result += f"Order: {result_dict['order_id']}\n"
        result += f"Product: {result_dict['product']}\n"
        result += f"Refund Amount: ${result_dict['refund_amount']}\n"
        result += f"Estimated Processing Time: {result_dict['estimated_days']}"
        log(f"✅ [MCP] Refund initiated successfully")
    else:
        result = f"❌ {result_dict['message']}"
        log(f"❌ [MCP] Refund initiation failed")
    
    return [TextContent(type="text", text=result)]


# Main
async def main():
    """Run the MCP server - silent mode for stdio protocol"""
    # Log to stderr so it doesn't interfere with MCP protocol
    log("="*60)
    log("  E-COMMERCE MCP SERVER")
    log("="*60)
    log("\nServer running (logs to stderr)...\n")
    
    try:
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options()
            )
    except KeyboardInterrupt:
        log("\nServer interrupted")
    except Exception as e:
        log(f"\nServer error: {e}")
    finally:
        log(" Server shutting down...\n")


if __name__ == "__main__":
    asyncio.run(main())