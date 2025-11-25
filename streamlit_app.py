"""
E-Commerce Support Chatbot - Streamlit Interface
Refactored to use the SAME LangGraph workflow as CLI
"""

import streamlit as st
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Import the COMPLETE workflow from agent_with_mcp.py
from agent_with_mcp import app as langgraph_app, mcp_db, n8n

load_dotenv()

# Page config
st.set_page_config(
    page_title="E-Commerce Support",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# Clean CSS
st.markdown("""
<style>
    .main {padding-top: 2rem;}
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    .stChatMessage {padding: 1rem; border-radius: 8px; margin-bottom: 1rem;}
    .status-connected {color: #28a745; font-weight: 500;}
    .status-disconnected {color: #dc3545; font-weight: 500;}
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "mcp_connected" not in st.session_state:
    st.session_state.mcp_connected = False
if "mcp_process" not in st.session_state:
    st.session_state.mcp_process = None
if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None
if "sentiment_scores" not in st.session_state:
    st.session_state.sentiment_scores = []
if "conversation_start" not in st.session_state:
    st.session_state.conversation_start = None
if "conversation_history" not in st.session_state:
    st.session_state.conversation_history = []  # For LangGraph state

# Helper functions
def start_mcp_server():
    """Start MCP server as subprocess"""
    if st.session_state.mcp_process is None:
        try:
            server_path = Path(__file__).parent / "ecommerce_mcp_server.py"
            process = subprocess.Popen(
                [sys.executable, str(server_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            st.session_state.mcp_process = process
            time.sleep(2)  # Give server time to start
            return True
        except Exception as e:
            st.error(f"Failed to start MCP server: {e}")
            return False
    return True


def connect_mcp():
    """Connect to MCP server"""
    if not st.session_state.mcp_connected:
        try:
            mcp_db.connect()
            st.session_state.mcp_connected = True
            return True
        except Exception as e:
            st.error(f"MCP connection failed: {e}")
            return False
    return True


def send_to_n8n():
    """Send conversation data to n8n webhook"""
    if not st.session_state.messages or len(st.session_state.messages) == 0:
        return
    
    try:
        # Calculate average sentiment
        avg_sentiment = (
            sum(st.session_state.sentiment_scores) / len(st.session_state.sentiment_scores)
            if st.session_state.sentiment_scores else 0
        )
        
        # Calculate duration
        duration = int(time.time() - st.session_state.conversation_start) if st.session_state.conversation_start else 0
        
        # Prepare full conversation for n8n
        full_conversation = []
        for msg in st.session_state.messages:
            conv_entry = {
                "role": msg["role"],
                "content": msg["content"],
                "timestamp": msg.get("timestamp", datetime.now().isoformat())
            }
            if msg["role"] == "assistant" and "metadata" in msg:
                conv_entry["category"] = msg["metadata"].get("category", "")
                conv_entry["sentiment"] = msg["metadata"].get("sentiment", "")
            full_conversation.append(conv_entry)
        
        # Prepare conversation data
        conversation_data = {
            "conversation_id": st.session_state.conversation_id,
            "user_id": st.session_state.user_id,
            "sentiment_score": avg_sentiment,
            "summary": f"Conversation with {len(st.session_state.messages) // 2} exchanges",
            "resolved": True,
            "category": st.session_state.messages[-1].get("metadata", {}).get("category", "general") if st.session_state.messages else "general",
            "message_count": len(st.session_state.messages) // 2,
            "duration": duration,
            "full_conversation": full_conversation,
            "timestamp": datetime.now().isoformat()
        }
        
        # Send to n8n
        n8n.on_chat_completed(conversation_data)
        st.success("✅ Conversation data sent to n8n")
    except Exception as e:
        st.warning(f"⚠️ Could not send to n8n: {e}")


def cleanup_on_logout():
    """Clean up resources on logout"""
    # Terminate MCP server
    if st.session_state.mcp_process:
        try:
            st.session_state.mcp_process.terminate()
            st.session_state.mcp_process.wait(timeout=2)
        except:
            try:
                st.session_state.mcp_process.kill()
            except:
                pass
    
    # Safe cleanup of MCP client
    if mcp_db:
        mcp_db.safe_cleanup()
    
    # Reset connection state
    st.session_state.mcp_connected = False
    st.session_state.mcp_process = None


def process_message(query, user_id):
    """
    Process message using the SAME LangGraph workflow as CLI
    This is the key change - we now use the full workflow!
    """
    # Prepare state for LangGraph
    state = {
        "query": query,
        "user_id": user_id,
        "category": "",
        "sentiment": "",
        "response": "",
        "history": st.session_state.conversation_history,  # Pass conversation history
        "needs_mcp": False,
        "mcp_results": ""
    }
    
    # Run through the SAME LangGraph workflow as CLI
    result = langgraph_app.invoke(state)
    
    # Update conversation history for next turn
    st.session_state.conversation_history.append(f"User: {query}")
    st.session_state.conversation_history.append(f"Bot: {result['response']}")
    
    return {
        "response": result["response"],
        "category": result.get("category", "General"),
        "sentiment": result.get("sentiment", "Neutral")
    }


# Sidebar
with st.sidebar:
    st.title("E-Commerce Support")
    
    if st.session_state.mcp_connected:
        st.markdown('<p class="status-connected">✅ Connected</p>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="status-disconnected">❌ Disconnected</p>', unsafe_allow_html=True)
    
    st.divider()
    
    if st.session_state.user_id is None:
        st.subheader("Login")
        user_id_input = st.text_input("Enter User ID", placeholder="123 or 456")
        
        if st.button("Login", type="primary", use_container_width=True):
            if user_id_input:
                # Start MCP and connect
                if start_mcp_server() and connect_mcp():
                    st.session_state.user_id = user_id_input
                    st.session_state.conversation_id = f"conv_{user_id_input}_{int(time.time())}"
                    st.session_state.conversation_start = time.time()
                    st.session_state.sentiment_scores = []
                    st.session_state.messages = []
                    st.session_state.conversation_history = []
                    st.success(f"✅ Logged in as User {user_id_input}")
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error("❌ Failed to connect to MCP server")
            else:
                st.warning("⚠️ Please enter a user ID")
    else:
        st.success(f"👤 User {st.session_state.user_id}")
        
        st.divider()
        
        # Conversation metrics
        if st.session_state.conversation_start:
            duration = int(time.time() - st.session_state.conversation_start)
            mins, secs = divmod(duration, 60)
            st.metric("Duration", f"{mins}m {secs}s")
        
        st.metric("Messages", len(st.session_state.messages) // 2)
        
        if st.session_state.sentiment_scores:
            avg_sentiment = sum(st.session_state.sentiment_scores) / len(st.session_state.sentiment_scores)
            sentiment_emoji = "😊" if avg_sentiment > 0.3 else "😐" if avg_sentiment > -0.3 else "😞"
            st.metric("Avg Sentiment", f"{sentiment_emoji} {avg_sentiment:.2f}")
        
        st.divider()
        
        if st.button("Clear Chat", use_container_width=True):
            send_to_n8n()  # Send conversation data before clearing
            st.session_state.messages = []
            st.session_state.sentiment_scores = []
            st.session_state.conversation_history = []
            st.session_state.conversation_id = f"conv_{st.session_state.user_id}_{int(time.time())}"
            st.session_state.conversation_start = time.time()
            st.success("✅ Chat cleared")
            time.sleep(0.5)
            st.rerun()
        
        if st.button("Logout", use_container_width=True):
            send_to_n8n()  # Send conversation data before logout
            cleanup_on_logout()
            st.session_state.user_id = None
            st.session_state.messages = []
            st.session_state.sentiment_scores = []
            st.session_state.conversation_history = []
            st.session_state.conversation_id = None
            st.session_state.conversation_start = None
            st.success("✅ Logged out")
            time.sleep(0.5)
            st.rerun()
    
    st.divider()
    st.caption("📋 Test Users")
    st.caption("• User 123 (John Doe)")
    st.caption("• User 456 (Jane Smith)")
    
    st.divider()
    st.caption("💡 Try asking:")
    st.caption("• Show my orders")
    st.caption("• Do you have iPhone?")
    st.caption("• Cancel order ORD-003")

# Main chat interface
if st.session_state.user_id is None:
    st.title("🛍️ Welcome to E-Commerce Support")
    st.info("👈 Please login with your User ID in the sidebar to start chatting.")
    
    st.subheader("✨ What Can I Help You With?")
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("**📦 Orders**")
        st.markdown("- Check order status")
        st.markdown("- Track delivery")
        st.markdown("- Cancel orders")
        st.markdown("- Request refunds")
    
    with col2:
        st.markdown("**🛒 Products**")
        st.markdown("- Search products")
        st.markdown("- Check availability")
        st.markdown("- View pricing")
        st.markdown("- Stock information")
    
    st.divider()
    
    st.subheader("🚀 Powered By")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info("**LangGraph**\nWorkflow orchestration")
    with col2:
        st.info("**MCP Protocol**\nSecure data access")
    with col3:
        st.info("**Groq LLM**\nIntelligent responses")

else:
    st.title("💬 Support Chat")
    
    # Display chat messages
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            
            # Show metadata for assistant messages
            if message["role"] == "assistant" and "metadata" in message:
                with st.expander("📊 Details"):
                    col1, col2 = st.columns(2)
                    with col1:
                        category = message["metadata"].get("category", "Unknown")
                        st.caption(f"**Category:** {category}")
                    with col2:
                        sentiment = message["metadata"].get("sentiment", "Unknown")
                        sentiment_color = "🟢" if sentiment == "Positive" else "🔴" if sentiment == "Negative" else "🟡"
                        st.caption(f"**Sentiment:** {sentiment_color} {sentiment}")
    
    # Chat input
    if prompt := st.chat_input("Type your message... (or 'quit' to end conversation)"):
        # Check for quit commands
        if prompt.lower() in ["quit", "q", "exit", "end", "bye", "goodbye"]:
            with st.chat_message("assistant"):
                st.markdown("👋 Thank you for chatting with us! Sending conversation data to analytics...")
            
            send_to_n8n()
            time.sleep(1)
            
            # Clear conversation but stay logged in
            st.session_state.messages = []
            st.session_state.sentiment_scores = []
            st.session_state.conversation_history = []
            st.session_state.conversation_id = f"conv_{st.session_state.user_id}_{int(time.time())}"
            st.session_state.conversation_start = time.time()
            st.rerun()
        
        # Add user message to chat
        timestamp = datetime.now().isoformat()
        st.session_state.messages.append({
            "role": "user",
            "content": prompt,
            "timestamp": timestamp
        })
        
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Process message using LangGraph workflow
        with st.chat_message("assistant"):
            with st.spinner("🤔 Processing..."):
                try:
                    result = process_message(prompt, st.session_state.user_id)
                    response = result["response"]
                    category = result["category"]
                    sentiment = result["sentiment"]
                    
                    st.markdown(response)
                    
                    # Show metadata
                    with st.expander("📊 Details"):
                        col1, col2 = st.columns(2)
                        with col1:
                            st.caption(f"**Category:** {category}")
                        with col2:
                            sentiment_color = "🟢" if sentiment == "Positive" else "🔴" if sentiment == "Negative" else "🟡"
                            st.caption(f"**Sentiment:** {sentiment_color} {sentiment}")
                
                except Exception as e:
                    st.error(f"❌ Error processing message: {e}")
                    response = "I apologize, but I encountered an error processing your request. Please try again."
                    category = "Error"
                    sentiment = "Neutral"
        
        # Save assistant message
        assistant_timestamp = datetime.now().isoformat()
        st.session_state.messages.append({
            "role": "assistant",
            "content": response,
            "timestamp": assistant_timestamp,
            "metadata": {
                "category": category,
                "sentiment": sentiment
            }
        })
        
        # Track sentiment and send alerts to n8n
        if sentiment == "Negative":
            sentiment_score = -0.7
            st.session_state.sentiment_scores.append(sentiment_score)
            
            # Send negative sentiment alert to n8n
            try:
                n8n.on_negative_sentiment({
                    "conversation_id": st.session_state.conversation_id,
                    "user_id": st.session_state.user_id,
                    "sentiment_score": sentiment_score,
                    "message": prompt,
                    "timestamp": assistant_timestamp
                })
            except Exception as e:
                # Silent fail for n8n alerts
                pass
        
        elif sentiment == "Positive":
            st.session_state.sentiment_scores.append(0.8)
        else:
            st.session_state.sentiment_scores.append(0.0)
        
        st.rerun()


# Footer
st.divider()
st.caption("🤖 Powered by LangGraph + MCP Protocol + Groq LLM | Built with Streamlit")