"""
n8n Integration Module
Connects AI Agent to n8n workflows
"""

import requests
from datetime import datetime
from typing import Dict, Any

class N8NIntegration:
    def __init__(self, n8n_url: str = "http://localhost:5678"):
        """
        Initialize n8n integration
        
        Args:
            n8n_url: Base URL of your n8n instance
        """
        self.base_url = n8n_url
        print(f"✅ n8n Integration initialized: {n8n_url}")
    
    def trigger_workflow(self, webhook_path: str, data: Dict[str, Any]) -> Dict:
        """
        Trigger an n8n workflow via webhook
        
        Args:
            webhook_path: The webhook path (e.g., 'chat-completed')
            data: Data to send to n8n
            
        Returns:
            Dict with success status and response
        """
        url = f"{self.base_url}/webhook-test/{webhook_path}"
        
        try:
            print(f"\n📤 [n8n] Sending to: {webhook_path}")
            
            response = requests.post(
                url,
                json=data,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            print(f"✅ [n8n] Response: {response.status_code}")
            
            return {
                "success": True,
                "status_code": response.status_code,
                "response": response.json() if response.text else {}
            }
        
        except requests.exceptions.ConnectionError:
            print(f"⚠️ [n8n] Connection failed - Is n8n running?")
            return {"success": False, "error": "n8n not reachable"}
        
        except requests.exceptions.Timeout:
            print(f"⚠️ [n8n] Request timeout")
            return {"success": False, "error": "Timeout"}
        
        except Exception as e:
            print(f"❌ [n8n] Error: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def on_chat_completed(self, conversation_data: Dict) -> Dict:
        """
        Called when chat conversation ends
        Sends data to n8n for post-processing
        
        Args:
            conversation_data: Dict containing conversation details
            
        Returns:
            Dict with success status
        """
        # # DEBUG: Check what we received
        # print(f"\n [n8n DEBUG] Received conversation_data keys: {conversation_data.keys()}")
        # print(f" [n8n DEBUG] full_conversation in data: {'full_conversation' in conversation_data}")
        # if 'full_conversation' in conversation_data:
        #     print(f" [n8n DEBUG] full_conversation length: {len(conversation_data.get('full_conversation', []))}")
        
        payload = {
            "event": "chat_completed",
            "timestamp": datetime.now().isoformat(),
            "conversation_id": conversation_data.get("conversation_id", "unknown"),
            "user_id": conversation_data.get("user_id"),
            "user_email": conversation_data.get("user_email", "user@example.com"),
            "sentiment_score": conversation_data.get("sentiment_score", 0),
            "summary": conversation_data.get("summary", ""),
            "resolved": conversation_data.get("resolved", True),
            "category": conversation_data.get("category", "general"),
            "message_count": conversation_data.get("message_count", 0),
            "duration_seconds": conversation_data.get("duration", 0),
            "full_conversation": conversation_data.get("full_conversation", [])
        }
        
        # # DEBUG: Check payload
        # print(f"🔍 [n8n DEBUG] Payload keys: {payload.keys()}")
        # print(f"🔍 [n8n DEBUG] Payload full_conversation length: {len(payload.get('full_conversation', []))}")
        
        return self.trigger_workflow("chat-completed", payload)
    def on_negative_sentiment(self, alert_data: Dict) -> Dict:
        """
        Called when negative sentiment detected
        Alerts team immediately
        
        Args:
            alert_data: Dict with sentiment alert details
            
        Returns:
            Dict with success status
        """
        payload = {
            "event": "negative_sentiment_alert",
            "timestamp": datetime.now().isoformat(),
            "user_id": alert_data.get("user_id"),
            "user_email": alert_data.get("user_email"),
            "sentiment_score": alert_data.get("sentiment_score"),
            "message": alert_data.get("message"),
            "conversation_id": alert_data.get("conversation_id")
        }
        
        print(f" [n8n] Negative sentiment alert triggered!")
        return self.trigger_workflow("negative-sentiment", payload)
    
    def on_ticket_created(self, ticket_data: Dict) -> Dict:
        """
        Called when support ticket is created
        
        Args:
            ticket_data: Dict with ticket details
            
        Returns:
            Dict with success status
        """
        payload = {
            "event": "ticket_created",
            "timestamp": datetime.now().isoformat(),
            "ticket_id": ticket_data.get("ticket_id"),
            "user_id": ticket_data.get("user_id"),
            "priority": ticket_data.get("priority", "medium"),
            "category": ticket_data.get("category"),
            "description": ticket_data.get("description")
        }
        
        return self.trigger_workflow("ticket-created", payload)


# Quick test function
def test_n8n_connection():
    """Test if n8n is reachable"""
    n8n = N8NIntegration()
    
    test_data = {
        "test": True,
        "message": "Hello from AI Agent!",
        "timestamp": datetime.now().isoformat()
    }
    
    result = n8n.trigger_workflow("test", test_data)
    
    if result["success"]:
        print("\n✅ n8n integration working!")
    else:
        print("\n❌ n8n integration failed!")
        print(f"Error: {result.get('error')}")
    
    return result


if __name__ == "__main__":
    # Run test
    test_n8n_connection()