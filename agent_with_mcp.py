from typing import Dict, TypedDict
from langgraph.graph import StateGraph, END
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv
import time
from datetime import datetime
import sys
#  REMOVED: from db_tools import DB_TOOLS
#  NEW: Using MCP instead
from ecommerce_mcp_client import EcommerceDB
from n8n_integration import N8NIntegration

load_dotenv()
n8n = N8NIntegration()

#  NEW: Initialize MCP client
mcp_db = EcommerceDB()

# State definition
class State(TypedDict):
    query: str
    user_id: str
    category: str
    sentiment: str
    response: str
    history: list
    needs_mcp: bool  # Flag if MCP query needed
    mcp_results: str  # Store MCP results

# Initialize LLM (no tools bound yet - we'll handle MCP differently)
llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)


# ============================================
# Workflow Functions
# ============================================

def categorize(state: State) -> State:
    """Categorize the customer query"""
    prompt = ChatPromptTemplate.from_template(
        "Categorize the following customer query into one of these categories: "
        "Technical, Billing, General, Order, Product, Inventory. "
        "Choose 'Order' for order status/tracking. "
        "Choose 'Product' for product searches and availability. "
        "Choose 'Inventory' for stock questions. "
        "Query: {query}"
    )
    chain = prompt | llm
    category = chain.invoke({"query": state["query"]}).content
    print(f" Category: {category.strip()}")
    return {"category": category.strip()}


def analyze_sentiment(state: State) -> State:
    """Analyze sentiment as Positive, Neutral, or Negative"""
    prompt = ChatPromptTemplate.from_template(
        "Analyze the sentiment of the following customer query. "
        "Respond with 'Positive', 'Neutral', or 'Negative'. Query: {query}"
    )
    chain = prompt | llm
    sentiment = chain.invoke({"query": state["query"]}).content
    print(f" Sentiment: {sentiment.strip()}")
    return {"sentiment": sentiment.strip()}


def check_needs_mcp(state: State) -> State:
    """Determine if we need to query via MCP"""
    query_lower = state["query"].lower()
    category_lower = state["category"].lower()
    
    # Keywords that trigger MCP usage
    mcp_keywords = [
        "order", "delivery", "shipped", "tracking",  # Order queries
        "product", "do you have", "in stock", "available",  # Product/inventory
        "cancel", "refund", "return",  # Order actions
        "price", "cost", "how much"  # Product pricing
    ]
    
    needs_mcp = (
        any(keyword in query_lower for keyword in mcp_keywords) or
        any(cat in category_lower for cat in ["order", "product", "inventory"])
    )
    
    print(f" Needs MCP: {needs_mcp}")
    return {"needs_mcp": needs_mcp, "mcp_results": ""}


def query_mcp(state: State) -> State:
    """
    Use AI to decide which MCP tool to call and execute it
    This replaces the old db_tools approach
    """
    print("\n [AGENT] Deciding which MCP tool to use...")
    
    system_prompt = f"""You are a database query assistant with access to MCP tools.
User ID: {state['user_id']}
User Query: {state['query']}

Available MCP tools:
ORDER TOOLS:
- get_user_orders(user_id) - Get all orders for user
- get_order_status(order_id) - Look up specific order by ID
- search_orders_by_status(user_id, status) - Search by status

PRODUCT TOOLS:
- search_products(query, category, max_price, in_stock_only) - Search products
- get_product_details(product_id) - Get product details
- check_product_stock(product_id) - Check stock availability

ORDER ACTION TOOLS:
- cancel_order(order_id, reason) - Cancel an order
- initiate_refund(order_id) - Initiate refund for order

Analyze the user's query and determine which tool(s) to use.
Respond with the tool name and parameters in this format:
TOOL: tool_name
PARAMS: {{param1: value1, param2: value2}}

If multiple tools needed, list them separately."""
    
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state["query"])
    ]
    
    response = llm.invoke(messages).content
    print(f" [AGENT] Decision: {response[:200]}...")
    
    # Parse the LLM's decision and call appropriate MCP tools
    results = []
    
    # Simple parsing (you can make this more robust)
    if "get_user_orders" in response.lower():
        print(f"  [MCP] Calling: get_user_orders")
        result = mcp_db.get_user_orders(state['user_id'])
        results.append(result)
    
    if "search_products" in response.lower():
        print(f"  [MCP] Calling: search_products")
        # Extract search query from user's question
        query = state["query"]
        result = mcp_db.search_products(query=query, in_stock_only=True)
        results.append(result)
    
    if "check_product_stock" in response.lower():
        # Try to extract product_id from query
        words = state["query"].split()
        for word in words:
            if word.startswith("PROD-"):
                print(f" [MCP] Calling: check_product_stock")
                result = mcp_db.check_product_stock(word)
                results.append(result)
                break
    
    if "get_order_status" in response.lower():
        # Try to extract order_id from query
        words = state["query"].split()
        for word in words:
            if word.startswith("ORD-"):
                print(f"  [MCP] Calling: get_order_status")
                result = mcp_db.get_order_status(word)
                results.append(result)
                break
    
    if "cancel_order" in response.lower():
        # Try to extract order_id
        words = state["query"].split()
        for word in words:
            if word.startswith("ORD-"):
                print(f"  [MCP] Calling: cancel_order")
                result = mcp_db.cancel_order(word, "Customer request")
                results.append(result)
                break
    
    if "initiate_refund" in response.lower():
        # Try to extract order_id
        words = state["query"].split()
        for word in words:
            if word.startswith("ORD-"):
                print(f"  [MCP] Calling: initiate_refund")
                result = mcp_db.initiate_refund(word)
                results.append(result)
                break
    
    # If no specific tool detected, default to get_user_orders
    if not results:
        print(f"  [MCP] Default: get_user_orders")
        result = mcp_db.get_user_orders(state['user_id'])
        results.append(result)
    
    combined_results = "\n\n".join(results)
    print(f"[MCP] Got results")
    return {"mcp_results": combined_results}


def handle_with_mcp(state: State) -> State:
    """
    Handle response using MCP results
    Works for Order, Product, and Inventory categories
    """
    context = "\n".join(state["history"])
    mcp_info = state.get("mcp_results", "No information available")
    
    prompt = ChatPromptTemplate.from_template(
        "You are a helpful e-commerce customer support assistant.\n\n"
        "Database Information from MCP:\n{mcp_info}\n\n"
        "Conversation History:\n{context}\n\n"
        "User Query: {query}\n\n"
        "Provide a helpful, natural response based on the database information. "
        "If the user cancelled an order or initiated a refund, confirm it clearly."
    )
    chain = prompt | llm
    response = chain.invoke({
        "query": state["query"],
        "context": context,
        "mcp_info": mcp_info
    }).content
    return {"response": response}


def handle_technical(state: State) -> State:
    """Provide a technical support response"""
    context = "\n".join(state["history"])
    prompt = ChatPromptTemplate.from_template(
        "You are a technical support assistant. "
        "History:\n{context}\n\nUser: {query}\n\nResponse:"
    )
    chain = prompt | llm
    response = chain.invoke({"query": state["query"], "context": context}).content
    return {"response": response}


def handle_billing(state: State) -> State:
    """Provide a billing support response"""
    context = "\n".join(state["history"])
    prompt = ChatPromptTemplate.from_template(
        "You are a billing support assistant. "
        "History:\n{context}\n\nUser: {query}\n\nResponse:"
    )
    chain = prompt | llm
    response = chain.invoke({"query": state["query"], "context": context}).content
    return {"response": response}


def handle_general(state: State) -> State:
    """Provide a general support response"""
    context = "\n".join(state["history"])
    prompt = ChatPromptTemplate.from_template(
        "You are a general customer support assistant. "
        "History:\n{context}\n\nUser: {query}\n\nResponse:"
    )
    chain = prompt | llm
    response = chain.invoke({"query": state["query"], "context": context}).content
    return {"response": response}


def escalate(state: State) -> State:
    """Escalate to human agent for negative sentiment"""
    return {"response": "This query has been escalated to a human agent due to its negative sentiment."}


# ============================================
# Routing Functions
# ============================================

def route_after_sentiment(state: State) -> str:
    """Route after sentiment analysis"""
    if state["sentiment"] == "Negative":
        return "escalate"
    return "check_mcp"


def route_after_mcp_check(state: State) -> str:
    """Route based on whether MCP query is needed"""
    if state["needs_mcp"]:
        return "query_mcp"
    
    # No MCP needed, route based on category
    category = state["category"].lower()
    if category.startswith("technical"):
        return "handle_technical"
    elif category.startswith("billing"):
        return "handle_billing"
    else:
        return "handle_general"


# ============================================
# Build Workflow Graph
# ============================================

workflow = StateGraph(State)

# Add nodes
workflow.add_node("categorize", categorize)
workflow.add_node("sentiment", analyze_sentiment)
workflow.add_node("check_mcp", check_needs_mcp)
workflow.add_node("query_mcp", query_mcp)
workflow.add_node("handle_with_mcp", handle_with_mcp)
workflow.add_node("handle_technical", handle_technical)
workflow.add_node("handle_billing", handle_billing)
workflow.add_node("handle_general", handle_general)
workflow.add_node("escalate", escalate)

# Set entry point
workflow.set_entry_point("categorize")

# Add edges
workflow.add_edge("categorize", "sentiment")
workflow.add_conditional_edges("sentiment", route_after_sentiment, {
    "escalate": "escalate",
    "check_mcp": "check_mcp"
})
workflow.add_conditional_edges("check_mcp", route_after_mcp_check, {
    "query_mcp": "query_mcp",
    "handle_technical": "handle_technical",
    "handle_billing": "handle_billing",
    "handle_general": "handle_general"
})
workflow.add_edge("query_mcp", "handle_with_mcp")
workflow.add_edge("handle_with_mcp", END)
workflow.add_edge("handle_technical", END)
workflow.add_edge("handle_billing", END)
workflow.add_edge("handle_general", END)
workflow.add_edge("escalate", END)

app = workflow.compile()


# ============================================
# Chat Loop
# ============================================

def run_chat():
    print("\n" + "="*70)
    print("  E-COMMERCE SUPPORT CHATBOT WITH MCP")
    print("="*70)
    print("\n✨ NEW FEATURES:")
    print("  - Product search: 'Do you have iPhone 15?'")
    print("  - Stock check: 'Is PROD-001 in stock?'")
    print("  - Cancel order: 'Cancel order ORD-003'")
    print("  - Refund: 'Refund order ORD-002'")
    print("\nAvailable test users:")
    print("  - User 123 (John Doe): Has 2 orders")
    print("  - User 456 (Jane Smith): Has 2 orders")
    print("\nType 'exit' to quit\n")
    
    # ⭐ Connect to MCP server
    print(" Connecting to MCP server...")
    try:
        mcp_db.connect()
        print("MCP connected!\n", file=sys.stderr)
    except Exception as e:
        print(f"MCP connection failed: {e}", file=sys.stderr)
        print("Please start the MCP server first: python ecommerce_mcp_server.py", file=sys.stderr)
        return
    
    # Get user ID
    user_id = input("Enter your user ID (e.g., 123 or 456): ").strip()
    if not user_id:
        user_id = "123"
    
    print(f"\n👤 Logged in as User {user_id}\n", file=sys.stderr)
    
    state = {
        "query": "",
        "user_id": user_id,
        "category": "",
        "sentiment": "",
        "response": "",
        "history": [],
        "needs_mcp": False,
        "mcp_results": ""
    }
    
    conversation_start = time.time()
    conversation_id = f"conv_{user_id}_{int(time.time())}"
    message_count = 0
    sentiment_scores = []
    full_conversation = []
    
    try:
        while True:
            query = input("\nYou: ").strip()
            
            if query.lower() in ["exit", "quit", "q"]:
                duration = int(time.time() - conversation_start)
                avg_sentiment = sum(sentiment_scores) / len(sentiment_scores) if sentiment_scores else 0
                
                # Send to n8n
                print("\n📤 Sending to n8n...")
                conversation_data = {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "sentiment_score": avg_sentiment,
                    "summary": f"Conversation about {state.get('category', 'general')}",
                    "resolved": True,
                    "category": state.get("category", "general"),
                    "message_count": message_count,
                    "duration": duration,
                    "full_conversation": full_conversation
                }
                n8n.on_chat_completed(conversation_data)
                
                print("\n👋 Goodbye!\n", file=sys.stderr)
                break
            
            if not query:
                continue
            
            message_count += 1
            full_conversation.append({
                "role": "user",
                "content": query,
                "timestamp": datetime.now().isoformat()
            })
            
            print()
            state["query"] = query
            result = app.invoke(state)
            response = result["response"]
            
            full_conversation.append({
                "role": "assistant",
                "content": response,
                "timestamp": datetime.now().isoformat(),
                "category": result.get("category", ""),
                "sentiment": result.get("sentiment", "")
            })
            
            print(f"\nBot: {response}\n", file=sys.stderr)
            print("-" * 70, file=sys.stderr)
            
            # Track sentiment
            sentiment = result.get("sentiment", "Neutral")
            if "negative" in sentiment.lower():
                sentiment_score = -0.7
                sentiment_scores.append(sentiment_score)
                n8n.on_negative_sentiment({
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "sentiment_score": sentiment_score,
                    "message": query
                })
            elif "positive" in sentiment.lower():
                sentiment_scores.append(0.8)
            else:
                sentiment_scores.append(0.0)
            
            state["history"].append(f"User: {query}")
            state["history"].append(f"Bot: {response}")
    
    finally:
        # Disconnect from MCP
        print("\nDisconnecting from MCP...", file=sys.stderr)
        mcp_db.disconnect()


if __name__ == "__main__":
    run_chat()