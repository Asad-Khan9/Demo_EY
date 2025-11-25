"""
E-Commerce MCP Client
Connects to the E-Commerce MCP Server for database operations
"""

import asyncio
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class EcommerceMCPClient:
    """Async MCP client for e-commerce operations"""
    
    def __init__(self):
        self.session = None
        self.exit_stack = AsyncExitStack()
        
    async def connect(self):
        """Connect to the MCP server"""
        server_params = StdioServerParameters(
            command="python",
            args=["ecommerce_mcp_server.py"],
        )
        
        stdio_transport = await self.exit_stack.enter_async_context(
            stdio_client(server_params)
        )
        self.stdio, self.write = stdio_transport
        self.session = await self.exit_stack.enter_async_context(
            ClientSession(self.stdio, self.write)
        )
        
        await self.session.initialize()
        print(" Connected to E-Commerce MCP Server")
        
    async def disconnect(self):
        """Disconnect from the MCP server"""
        try:
            await self.exit_stack.aclose()
            print(" Disconnected from MCP server")
        except Exception as e:
            print(f" Disconnect warning: {e}")
    
    async def call_tool(self, tool_name: str, arguments: dict):
        """Call any MCP tool"""
        if not self.session:
            raise RuntimeError("Not connected to MCP server")
        
        result = await self.session.call_tool(tool_name, arguments=arguments)
        return result.content[0].text
    
    # ============================================
    # ORDER QUERIES
    # ============================================
    
    async def get_user_orders(self, user_id: str):
        """Get all orders for a user"""
        return await self.call_tool("get_user_orders", {"user_id": user_id})
    
    async def get_order_status(self, order_id: str):
        """Get specific order details"""
        return await self.call_tool("get_order_status", {"order_id": order_id})
    
    async def search_orders_by_status(self, user_id: str, status: str):
        """Search orders by status"""
        return await self.call_tool("search_orders_by_status", {
            "user_id": user_id,
            "status": status
        })
    
    # ============================================
    # INVENTORY QUERIES
    # ============================================
    
    async def search_products(self, query: str = None, category: str = None, 
                             max_price: float = None, in_stock_only: bool = False):
        """Search products"""
        args = {}
        if query:
            args["query"] = query
        if category:
            args["category"] = category
        if max_price:
            args["max_price"] = max_price
        if in_stock_only:
            args["in_stock_only"] = in_stock_only
        
        return await self.call_tool("search_products", args)
    
    async def get_product_details(self, product_id: str):
        """Get product details"""
        return await self.call_tool("get_product_details", {"product_id": product_id})
    
    async def check_product_stock(self, product_id: str):
        """Check product stock"""
        return await self.call_tool("check_product_stock", {"product_id": product_id})
    
    # ============================================
    # ORDER ACTIONS
    # ============================================
    
    async def cancel_order(self, order_id: str, reason: str = None):
        """Cancel an order"""
        args = {"order_id": order_id}
        if reason:
            args["reason"] = reason
        
        return await self.call_tool("cancel_order", args)
    
    async def initiate_refund(self, order_id: str):
        """Initiate refund"""
        return await self.call_tool("initiate_refund", {"order_id": order_id})


# ============================================
# Synchronous Wrapper (for easy integration)
# ============================================

class EcommerceDB:
    """
    Synchronous wrapper for MCP client
    Use this in your agent for easy integration
    """
    
    def __init__(self):
        self.client = EcommerceMCPClient()
        self._loop = None
        self._connected = False
        
    def _get_loop(self):
        """Get or create event loop"""
        if self._loop is None:
            try:
                self._loop = asyncio.get_event_loop()
                # Check if loop is closed
                if self._loop.is_closed():
                    self._loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(self._loop)
            except RuntimeError:
                self._loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self._loop)
        return self._loop
    
    def connect(self):
        """Connect to MCP server (sync)"""
        loop = self._get_loop()
        loop.run_until_complete(self.client.connect())
        self._connected = True
    
    def disconnect(self):
        """Disconnect from MCP server (sync) - Safe version for Streamlit"""
        if not self._connected:
            return
        
        try:
            # Try to get the loop
            loop = self._get_loop()
            
            # Check if loop is running (Streamlit might have its own loop)
            if loop.is_running():
                # Create a task but don't wait for it (avoid blocking)
                asyncio.create_task(self.client.disconnect())
            else:
                # Safe to run synchronously
                loop.run_until_complete(self.client.disconnect())
            
            self._connected = False
        except Exception as e:
            # Silent fail - connection will be cleaned up by process termination
            print(f"⚠️ Disconnect handled: {e}", flush=True)
            self._connected = False
    
    def safe_cleanup(self):
        """
        Safe cleanup method - doesn't throw errors
        Use this in Streamlit logout instead of disconnect()
        """
        self._connected = False
        self._loop = None
        # Don't call disconnect - let the process handle cleanup
    
    # Order queries
    def get_user_orders(self, user_id: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.get_user_orders(user_id))
    
    def get_order_status(self, order_id: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.get_order_status(order_id))
    
    def search_orders_by_status(self, user_id: str, status: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.search_orders_by_status(user_id, status))
    
    # Inventory queries
    def search_products(self, query=None, category=None, max_price=None, in_stock_only=False):
        loop = self._get_loop()
        return loop.run_until_complete(
            self.client.search_products(query, category, max_price, in_stock_only)
        )
    
    def get_product_details(self, product_id: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.get_product_details(product_id))
    
    def check_product_stock(self, product_id: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.check_product_stock(product_id))
    
    # Order actions
    def cancel_order(self, order_id: str, reason=None):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.cancel_order(order_id, reason))
    
    def initiate_refund(self, order_id: str):
        loop = self._get_loop()
        return loop.run_until_complete(self.client.initiate_refund(order_id))


# ============================================
# Test Function
# ============================================

async def test_mcp():
    """Test the MCP client"""
    print("\n" + "="*60)
    print("TESTING E-COMMERCE MCP CLIENT")
    print("="*60 + "\n")
    
    client = EcommerceMCPClient()
    await client.connect()
    
    # Test order queries
    print("1️⃣ Testing: Get user orders")
    result = await client.get_user_orders("123")
    print(result)
    
    print("\n" + "-"*60 + "\n")
    
    # Test product search
    print("2️⃣ Testing: Search products")
    result = await client.search_products(query="iphone")
    print(result)
    
    print("\n" + "-"*60 + "\n")
    
    # Test stock check
    print("3️⃣ Testing: Check stock")
    result = await client.check_product_stock("PROD-001")
    print(result)
    
    print("\n" + "-"*60 + "\n")
    
    # Test cancel order
    print("4️⃣ Testing: Cancel order")
    result = await client.cancel_order("ORD-003", "Changed my mind")
    print(result)
    
    await client.disconnect()
    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(test_mcp())