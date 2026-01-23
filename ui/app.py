"""Streamlit UI for PoliSpace system."""
import sys
import os

# Add parent directory to path so we can import agents and other modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import logging
from datetime import datetime
from typing import Dict, Any
import json

from agents.workflow import get_workflow
from utils.state import EmergencyState, Role
from utils.config import config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Page config
st.set_page_config(
 page_title="PoliSpace - Emergency Response System",
 page_icon="",
 layout="wide"
)

# Custom CSS - Qdrant-inspired red/black/cosmic theme
st.markdown("""
<style>
 /* Main background - cosmic gradient */
 .main {
 background: linear-gradient(135deg, #0f0f1e 0%, #0a0a0a 50%, #1a1a1a 100%);
 }
 
 /* Cosmic stars effect */
 .main::before {
 content: '';
 position: fixed;
 top: 0;
 left: 0;
 right: 0;
 bottom: 0;
 background-image: 
 radial-gradient(2px 2px at 20% 30%, white, transparent),
 radial-gradient(2px 2px at 60% 70%, white, transparent),
 radial-gradient(1px 1px at 50% 50%, white, transparent);
 opacity: 0.3;
 z-index: 0;
 pointer-events: none;
 }
 
 .main-header {
 font-size: 2.5rem;
 font-weight: bold;
 color: white;
 text-align: center;
 padding: 1rem;
 background: linear-gradient(90deg, #dc1e32 0%, #a71828 50%, #8b5cf6 100%);
 border-radius: 10px;
 margin-bottom: 2rem;
 box-shadow: 0 4px 20px rgba(220, 30, 50, 0.3);
 }
 .case-id {
 background: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%);
 color: #dc1e32;
 padding: 0.5rem;
 border-radius: 5px;
 font-family: monospace;
 font-weight: bold;
 border: 1px solid #dc1e32;
 }
 .action-card {
 background: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%);
 color: #ededed;
 padding: 1rem;
 border-radius: 8px;
 border-left: 4px solid #dc1e32;
 margin: 0.5rem 0;
 box-shadow: 0 2px 10px rgba(220, 30, 50, 0.2);
 }
 .resource-card {
 background: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%);
 color: #ededed;
 padding: 0.8rem;
 border-radius: 5px;
 margin: 0.3rem 0;
 border-left: 3px solid #8b5cf6;
 font-weight: 500;
 box-shadow: 0 2px 10px rgba(139, 92, 246, 0.2);
 }
 .alert-critical {
 background: linear-gradient(135deg, #3d0a0f 0%, #1a0a0a 100%);
 color: #ff6b6b;
 padding: 1rem;
 border-radius: 5px;
 border-left: 4px solid #ff0000;
 margin: 0.5rem 0;
 font-weight: 600;
 box-shadow: 0 2px 10px rgba(255, 0, 0, 0.3);
 }
 .alert-high {
 background: linear-gradient(135deg, #3d2a0a 0%, #1a1a0a 100%);
 color: #ffb86c;
 padding: 1rem;
 border-radius: 5px;
 border-left: 4px solid #ff9900;
 margin: 0.5rem 0;
 font-weight: 600;
 box-shadow: 0 2px 10px rgba(255, 153, 0, 0.3);
 }
 .alert-success {
 background: linear-gradient(135deg, #0a3d1a 0%, #0a1a0a 100%);
 color: #69db7c;
 padding: 1rem;
 border-radius: 5px;
 border-left: 4px solid #4caf50;
 margin: 0.5rem 0;
 font-weight: 500;
 box-shadow: 0 2px 10px rgba(76, 175, 80, 0.3);
 }
 .alert-info {
 background: linear-gradient(135deg, #0a1a3d 0%, #0a0a1a 100%);
 color: #74c0fc;
 padding: 1rem;
 border-radius: 5px;
 border-left: 4px solid #3b82f6;
 margin: 0.5rem 0;
 font-weight: 500;
 }
</style>
""", unsafe_allow_html=True)


def initialize_session_state():
 """Initialize Streamlit session state."""
 if "workflow" not in st.session_state:
 st.session_state.workflow = get_workflow()
 
 if "current_state" not in st.session_state:
 st.session_state.current_state = st.session_state.workflow.start_new_case()
 
 if "chat_history" not in st.session_state:
 st.session_state.chat_history = []
 
 if "show_llm_thinking" not in st.session_state:
 st.session_state.show_llm_thinking = False
 
 if "all_allocated_resources" not in st.session_state:
 st.session_state.all_allocated_resources = []
 
 if "show_case_selector" not in st.session_state:
 st.session_state.show_case_selector = False
 
 # Initialize KnowledgeBase instance once for evidence retrieval
 if "kb_instance" not in st.session_state:
 from kb.knowledge_base import KnowledgeBase
 st.session_state.kb_instance = KnowledgeBase()


def main():
 """Main Streamlit application."""
 initialize_session_state()
 
 # Header
 st.markdown('<div class="main-header"> PoliSpace Emergency Response System</div>', unsafe_allow_html=True)
 
 # Sidebar
 with st.sidebar:
 st.header("System Controls")
 
 if st.button(" Start New Case", use_container_width=True):
 st.session_state.current_state = st.session_state.workflow.start_new_case()
 st.session_state.chat_history = []
 st.rerun()
 
 st.divider()
 
 # Current case info
 if st.session_state.current_state.get("case_id"):
 st.subheader("Current Case")
 st.markdown(f'<div class="case-id">Case ID: {st.session_state.current_state["case_id"][:8]}...</div>', unsafe_allow_html=True)
 
 if st.session_state.current_state.get("emergency_type"):
 st.write(f"**Type:** {st.session_state.current_state['emergency_type'].title()}")
 
 if st.session_state.current_state.get("urgency_level"):
 urgency = st.session_state.current_state["urgency_level"]
 color = {"critical": "", "high": "", "medium": "", "low": ""}.get(urgency, "")
 st.write(f"**Urgency:** {color} {urgency.title()}")
 
 st.divider()
 
 # Previous Cases Section
 st.subheader("Previous Cases")
 if st.button(" View Previous Cases", use_container_width=True):
 st.session_state.show_case_selector = not st.session_state.show_case_selector
 
 if st.session_state.show_case_selector:
 try:
 # Load all cases from KB
 all_cases = st.session_state.workflow.list_all_cases(limit=50)
 
 if all_cases:
 # Display cases in expanders
 st.write(f"Found {len(all_cases)} case(s)")
 
 for case in all_cases[:10]: # Show max 10 in sidebar
 # Safely handle case_id slicing
 case_id = case.get('case_id', 'unknown')
 case_id_short = case_id[:8] if case_id and len(case_id) >= 8 else case_id
 case_type = case.get('emergency_type', 'unknown')
 case_urgency = case.get('urgency_level', 'unknown')
 
 with st.expander(f" {case_id_short}... ({case_type})"):
 st.write(f"**Type:** {case_type}")
 st.write(f"**Urgency:** {case_urgency}")
 st.write(f"**Location:** {case.get('location', 'unknown')}")
 # Safe handling of created_at - ensure it's a string before slicing
 created_at = case.get('created_at', 'unknown')
 if created_at and created_at != 'unknown':
 created_at_display = str(created_at)[:16]
 else:
 created_at_display = 'unknown'
 st.write(f"**Created:** {created_at_display}")
 
 if st.button(f"Load Case", key=f"load_{case['case_id']}"):
 # Load this case into current state
 try:
 st.session_state.current_state = st.session_state.workflow.load_case_state(case['case_id'])
 st.success(f"Loaded case {case_id_short}")
 st.rerun()
 except Exception as e:
 st.error(f"Error loading case: {e}")
 else:
 st.info("No previous cases found")
 except Exception as e:
 st.error(f"Error loading cases: {e}")
 
 st.divider()
 
 # Role selection for summary
 st.subheader("View As")
 role = st.selectbox(
 "Select Role",
 options=[
 Role.DISPATCHER,
 Role.SUPERINTENDENT,
 Role.DETECTIVE,
 Role.CONSTABLE,
 Role.PUBLIC_RELATIONS,
 ],
 format_func=lambda x: x.replace("_", " ").title()
 )
 st.session_state.selected_role = role
 
 # Main content area - Tabs
 # Using list for flexible tab management
 tab_names = ["Emergency Call", "Summary", "Investigation", "Actions & Resources", "Knowledge Graph", "Query Cases"]
 tabs = st.tabs(tab_names)
 
 # Tab 1: Emergency Call Interface
 with tabs[0]:
 st.header("911 Emergency Call Interface")
 st.write("Communicate with the emergency dispatcher AI")
 
 # Call control buttons
 col_start, col_end = st.columns([1, 1])
 
 with col_start:
 if st.session_state.current_state.get("call_status") != "active":
 if st.button(" Start Call", use_container_width=True, key="start_call"):
 # Initialize call with greeting
 st.session_state.current_state = st.session_state.workflow.start_call(
 st.session_state.current_state
 )
 st.rerun()
 else:
 st.write("Call Active")
 
 with col_end:
 if st.session_state.current_state.get("call_status") == "active":
 if st.button(" End Call", use_container_width=True, key="end_call"):
 # End the call and trigger full workflow
 st.session_state.current_state = st.session_state.workflow.end_call(
 st.session_state.current_state
 )
 st.success("Call ended. Full workflow processing...")
 st.rerun()
 
 st.divider()
 
 # Show Thoughtful LLM analysis indicator
 if st.session_state.get("show_llm_thinking", False):
 st.info(" **Thoughtful LLM Analyzing...** Evaluating urgency, resource needs, and situation severity...")
 st.divider()
 
 # Show ALL allocated resources during the call (persistent display)
 all_resources = st.session_state.current_state.get("resources_allocated", [])
 if all_resources and st.session_state.current_state.get("call_status") == "active":
 with st.container():
 st.subheader(" Dispatched Resources (Real-Time)")
 for resource in all_resources:
 allocated_time = resource.get('allocated_at', 'unknown')
 if allocated_time != 'unknown':
 allocated_time = allocated_time[:16].replace('T', ' ')
 st.markdown(f"""
 <div class="resource-card">
 <strong> {resource.get('unit_id')}</strong> ({resource.get('type', 'Unknown').upper()})<br>
 Status: {resource.get('status', 'unknown')}<br>
 ETA: {resource.get('eta', 'unknown')}<br>
 Destination: {resource.get('destination', 'unknown')}<br>
 Allocated: {allocated_time}
 </div>
 """, unsafe_allow_html=True)
 st.divider()
 
 # Show authorities alerted
 authorities_alerted = st.session_state.current_state.get("authorities_alerted", [])
 if authorities_alerted and len(authorities_alerted) > 0 and st.session_state.current_state.get("call_status") == "active":
 with st.container():
 st.subheader(" Authorities Notified (Real-Time)")
 for authority in authorities_alerted:
 st.markdown(f"""
 <div class="alert-info">
 {authority}
 </div>
 """, unsafe_allow_html=True)
 st.divider()
 
 # Chat display
 chat_container = st.container()
 with chat_container:
 st.subheader("Call Transcript")
 for msg in st.session_state.current_state.get("messages", []):
 if msg["role"] == "user":
 with st.chat_message("user"):
 st.write(msg["content"])
 elif msg["role"] == "assistant":
 with st.chat_message("assistant"):
 st.write(msg["content"])
 
 # Chat input - only show if call is active or idle
 if st.session_state.current_state.get("call_status") in ["idle", "active"]:
 user_input = st.chat_input("Describe your emergency..." if st.session_state.current_state.get("call_status") == "idle" else "Continue describing...")
 
 if user_input:
 # Show LLM thinking indicator
 st.session_state.show_llm_thinking = True
 
 # Process message through workflow
 with st.spinner(" Fast Dispatcher responding... Thoughtful LLM analyzing..."):
 prev_resource_count = len(st.session_state.current_state.get("resources_allocated", []))
 prev_authority_count = len(st.session_state.current_state.get("authorities_alerted", []))
 
 st.session_state.current_state = st.session_state.workflow.process_message(
 st.session_state.current_state,
 user_input
 )
 
 # Check if new resources were allocated
 new_resource_count = len(st.session_state.current_state.get("resources_allocated", []))
 new_authority_count = len(st.session_state.current_state.get("authorities_alerted", []))
 
 # Show notifications
 if new_resource_count > prev_resource_count:
 st.toast(f" {new_resource_count - prev_resource_count} new resource(s) dispatched!", icon="")
 if new_authority_count > prev_authority_count:
 st.toast(f" {new_authority_count - prev_authority_count} authorit(ies) notified!", icon="")
 
 # Hide thinking indicator
 st.session_state.show_llm_thinking = False
 st.rerun()
 else:
 st.info(" Call has ended. Click 'Start New Case' to begin a new emergency call.")
 
 # Tab 2: Summary
 # Tab 2: Summary
 with tabs[1]:
 st.header("Case Summary")
 
 if st.session_state.current_state.get("summaries"):
 role = st.session_state.get("selected_role", Role.DISPATCHER)
 summary = st.session_state.workflow.get_summary(
 st.session_state.current_state,
 role
 )
 
 st.subheader(f"Summary for {role.replace('_', ' ').title()}")
 st.text(summary)
 else:
 st.info("Summary will be generated after initial response is complete.")
 
 # Show similar cases if available
 if st.session_state.current_state.get("similar_cases"):
 st.divider()
 st.subheader("Similar Cases")
 for i, case in enumerate(st.session_state.current_state["similar_cases"][:3]):
 with st.expander(f"Similar Case {i+1} (Similarity: {case.get('score', 0):.2%})"):
 st.json(case.get("metadata", {}))
 
 # Tab 3: Investigation
 # Tab 3: Investigation
 with tabs[2]:
 st.header("Investigation Management")
 
 col1, col2 = st.columns([2, 1])
 
 with col1:
 st.subheader("Add Evidence")
 
 evidence_type = st.selectbox(
 "Evidence Type",
 ["text", "image", "audio", "video", "document"]
 )
 
 evidence_description = st.text_area(
 "Evidence Description",
 placeholder="Describe the evidence..."
 )
 
 uploaded_file = st.file_uploader(
 "Upload Evidence File (optional)",
 type=["jpg", "png", "pdf", "mp3", "mp4", "txt"]
 )
 
 if st.button("Submit Evidence"):
 if evidence_description:
 file_path = None
 if uploaded_file:
 # In production, save the file
 file_path = f"evidence_{uploaded_file.name}"
 
 st.session_state.current_state = st.session_state.workflow.add_evidence(
 st.session_state.current_state,
 evidence_type,
 evidence_description,
 file_path
 )
 st.success("Evidence added successfully!")
 st.rerun()
 else:
 st.error("Please provide evidence description")
 
 with col2:
 st.subheader("Evidence Log")
 
 # Get case_id
 case_id = st.session_state.current_state.get("case_id")
 
 if case_id:
 # Use cached KnowledgeBase instance
 kb = st.session_state.kb_instance
 
 # Get evidence from Neo4j
 neo4j_evidence = kb.get_case_evidence_list(case_id)
 
 # Also get evidence from state
 state_evidence = st.session_state.current_state.get("evidence_collected", [])
 
 # Combine both sources
 all_evidence = []
 
 # Add Neo4j evidence
 for ev in neo4j_evidence:
 all_evidence.append({
 "evidence_id": ev.get("evidence_id"),
 "type": ev.get("evidence_type", "unknown"),
 "description": ev.get("description", ""),
 "timestamp": ev.get("timestamp", ""),
 "file_name": ev.get("file_name"),
 "from_neo4j": True
 })
 
 # Add state evidence that might not be in Neo4j yet
 for ev in state_evidence:
 all_evidence.append({
 "type": ev.get("type", "unknown"),
 "description": ev.get("description", ""),
 "timestamp": ev.get("timestamp", ""),
 "from_neo4j": False
 })
 
 if all_evidence:
 for i, evidence in enumerate(all_evidence):
 evidence_title = f"{evidence['type'].title()} Evidence"
 if evidence.get("file_name"):
 evidence_title += f" - {evidence['file_name']}"
 
 with st.expander(f"{evidence_title} {i+1}"):
 st.write(f"**Description:** {evidence['description']}")
 st.write(f"**Time:** {evidence.get('timestamp', 'N/A')}")
 
 # Add download/view functionality for Neo4j evidence
 if evidence.get("from_neo4j") and evidence.get("evidence_id"):
 # Fetch evidence file immediately to display
 file_data = kb.get_evidence_file(evidence["evidence_id"])
 if file_data:
 data, metadata = file_data
 if data:
 # Display based on type
 ev_type = metadata.get("evidence_type", "")
 if ev_type in ["text", "call_transcript"]:
 st.divider()
 st.subheader("Content:")
 # Decode once and limit size for performance
 content = data.decode("utf-8")
 max_chars = 5000 # Limit display size for performance
 if len(content) > max_chars:
 st.text_area("Full Content (truncated)", content[:max_chars] + "\n\n[Content truncated for display]", height=200, key=f"content_{evidence.get('evidence_id')}")
 st.caption(f"Showing first {max_chars} characters of {len(content)} total")
 else:
 st.text_area("Full Content", content, height=200, key=f"content_{evidence.get('evidence_id')}")
 elif ev_type == "image":
 st.divider()
 st.subheader("Image:")
 st.image(data)
 # Also provide download button
 file_name = metadata.get("file_name", "image.jpg")
 st.download_button(
 " Download Image",
 data=data,
 file_name=file_name,
 mime=metadata.get("mime_type", "image/jpeg"),
 key=f"download_{evidence.get('evidence_id')}"
 )
 else:
 # Provide download for other file types
 st.divider()
 file_name = metadata.get("file_name", "evidence_file")
 st.download_button(
 " Download File",
 data=data,
 file_name=file_name,
 mime=metadata.get("mime_type", "application/octet-stream"),
 key=f"download_{evidence.get('evidence_id')}"
 )
 else:
 st.warning("Evidence file not found in Neo4j")
 else:
 st.info("No evidence collected yet")
 else:
 st.info("No active case")
 
 # Investigation updates
 st.divider()
 st.subheader("Investigation Updates")
 
 updates = st.session_state.current_state.get("investigation_updates", [])
 if updates:
 for update in updates:
 investigator = update.get("investigator", "unknown").title()
 findings = update.get("findings", "No findings")
 
 with st.expander(f"{investigator} Investigator - {update.get('timestamp', '')}"):
 st.markdown(findings)
 else:
 st.info("No investigation updates yet")
 
 # Tab 4: Actions & Resources
 # Tab 4: Actions & Resources
 with tabs[3]:
 st.header("Actions & Resources")
 
 col1, col2 = st.columns(2)
 
 with col1:
 st.subheader("Resources Allocated")
 resources = st.session_state.current_state.get("resources_allocated", [])
 
 if resources:
 for resource in resources:
 st.markdown(f"""
 <div class="resource-card">
 <strong>{resource.get('unit_id', 'Unknown')}</strong> - {resource.get('type', 'Unknown').upper()}<br>
 Status: {resource.get('status', 'Unknown')}<br>
 ETA: {resource.get('eta', 'Unknown')}<br>
 Destination: {resource.get('destination', 'Unknown')}
 </div>
 """, unsafe_allow_html=True)
 else:
 st.info("No resources allocated yet")
 
 # Authorities alerted
 st.divider()
 st.subheader("Authorities Notified")
 authorities = st.session_state.current_state.get("authorities_alerted", [])
 if authorities:
 for authority in authorities:
 st.write(f" {authority}")
 else:
 st.info("No authorities alerted yet")
 
 with col2:
 st.subheader("Actions Taken")
 actions = st.session_state.current_state.get("actions_taken", [])
 
 if actions:
 for action in actions:
 st.markdown(f"""
 <div class="action-card">
 <strong>{action.get('agent', 'Unknown Agent')}</strong><br>
 Action: {action.get('action', 'Unknown action')}<br>
 <small>{action.get('timestamp', '')}</small>
 </div>
 """, unsafe_allow_html=True)
 else:
 st.info("No actions taken yet")
 
 # Alerts
 if st.session_state.current_state.get("alerts"):
 st.divider()
 st.subheader(" Alerts")
 
 for alert in st.session_state.current_state["alerts"]:
 severity = alert.get("severity", "medium")
 alert_class = f"alert-{severity}"
 
 st.markdown(f"""
 <div class="{alert_class}">
 <strong>{alert.get('type', 'Alert').upper()}</strong> - {severity.upper()}<br>
 {alert.get('message', 'No message')}
 </div>
 """, unsafe_allow_html=True)
 
 # Tab 5: Knowledge Graph
 # Tab 5: Knowledge Graph
 with tabs[4]:
 st.header(" Knowledge Graph Visualization")
 st.write("Interactive visualization of entities and relationships extracted from evidence")
 
 # Get case_id
 case_id = st.session_state.current_state.get("case_id")
 
 if case_id:
 # Use cached KnowledgeBase instance
 kb = st.session_state.kb_instance
 
 # Toggle between current case and all cases
 view_mode = st.radio(
 "View Mode",
 ["Current Case Only", "All Cases"],
 horizontal=True
 )
 
 if view_mode == "Current Case Only":
 graph_data = kb.get_case_knowledge_graph(case_id)
 else:
 graph_data = kb.get_all_knowledge_graph()
 
 nodes = graph_data.get("nodes", [])
 edges = graph_data.get("edges", [])
 
 if nodes:
 st.success(f"Found {len(nodes)} nodes and {len(edges)} relationships")
 
 # Display graph statistics
 col1, col2, col3 = st.columns(3)
 with col1:
 st.metric("Total Entities", len([n for n in nodes if n.get("type") == "entity"]))
 with col2:
 st.metric("Total Cases", len([n for n in nodes if n.get("type") == "case"]))
 with col3:
 st.metric("Total Evidence", len([n for n in nodes if n.get("type") == "evidence"]))
 
 st.divider()
 
 # Simple text-based graph display
 st.subheader("Graph Structure")
 
 # Display nodes by type
 st.write("**Entities:**")
 entity_nodes = [n for n in nodes if n.get("type") == "entity"]
 if entity_nodes:
 for node in entity_nodes:
 st.text(f" • {node.get('label', 'Unknown')}")
 else:
 st.text(" No entities found")
 
 st.write("**Relationships:**")
 if edges:
 for edge in edges:
 from_node = next((n for n in nodes if n.get("id") == edge.get("from")), None)
 to_node = next((n for n in nodes if n.get("id") == edge.get("to")), None)
 
 if from_node and to_node:
 from_label = from_node.get("label", "Unknown")
 to_label = to_node.get("label", "Unknown")
 rel_type = edge.get("type", "RELATED_TO")
 st.text(f" {from_label} --[{rel_type}]--> {to_label}")
 else:
 st.text(" No relationships found")
 
 st.divider()
 
 # Display raw graph data in JSON
 with st.expander("View Raw Graph Data (JSON)"):
 st.json({
 "nodes": nodes,
 "edges": edges
 })
 
 st.info(" Tip: For advanced visualization, consider integrating with Neo4j Browser or vis.js for interactive graph rendering.")
 else:
 st.info("No knowledge graph data available yet. Add evidence to see entities and relationships.")
 else:
 st.info("No active case. Start a case to view the knowledge graph.")
 
 # Tab 6: Query Cases (Investigator Interface)
 with tabs[5]:
 st.header(" Query Similar Cases")
 st.write("Search for cases similar to the current case using multi-evidence comparison")
 
 case_id = st.session_state.current_state.get("case_id")
 
 if case_id:
 kb = st.session_state.kb_instance
 
 # Query parameters
 col1, col2 = st.columns([2, 1])
 with col1:
 use_sinkhorn = st.checkbox(
 "Use Sinkhorn Algorithm (Multi-Evidence Matching)",
 value=True,
 help="Sinkhorn algorithm uses optimal transport to compare cases based on all evidence, not just a single embedding"
 )
 with col2:
 top_k = st.slider("Number of Results", min_value=1, max_value=10, value=5)
 
 # Optional filters
 with st.expander("Advanced Filters"):
 filter_type = st.selectbox(
 "Filter by Emergency Type",
 ["No Filter", "medical", "fire", "crime", "accident", "terrorism"],
 index=0
 )
 filter_urgency = st.selectbox(
 "Filter by Urgency",
 ["No Filter", "critical", "high", "medium", "low"],
 index=0
 )
 
 if st.button(" Search Similar Cases", type="primary"):
 with st.spinner("Searching for similar cases..."):
 # Build filters
 filters = {}
 if filter_type != "No Filter":
 filters["emergency_type"] = filter_type
 if filter_urgency != "No Filter":
 filters["urgency_level"] = filter_urgency
 
 try:
 # Search using Sinkhorn or traditional method
 if use_sinkhorn:
 st.info(" Using Sinkhorn algorithm for multi-evidence comparison...")
 similar_cases = kb.search_similar_cases_multi_evidence(
 case_id=case_id,
 top_k=top_k,
 filters=filters if filters else None,
 use_sinkhorn=True
 )
 else:
 # Fallback to traditional single-embedding search
 st.info(" Using traditional single-embedding comparison...")
 # Get case embedding
 case_data = kb.get_case_data(case_id)
 if case_data:
 from qdrant_client.models import Filter, FieldCondition, MatchValue
 results, _ = kb.client.scroll(
 collection_name=config.CASES_COLLECTION,
 scroll_filter=Filter(
 must=[FieldCondition(key="case_id", match=MatchValue(value=case_id))]
 ),
 limit=1,
 with_vectors=True
 )
 if results:
 import numpy as np
 query_embedding = np.array(results[0].vector)
 similar_cases = kb.search_similar_cases(
 query_embedding,
 top_k=top_k,
 filters=filters if filters else None,
 exclude_case_id=case_id
 )
 else:
 similar_cases = []
 else:
 similar_cases = []
 
 if similar_cases:
 st.success(f"Found {len(similar_cases)} similar case(s)")
 
 # Display each similar case with Neo4j context
 for i, case in enumerate(similar_cases, 1):
 with st.expander(f"#{i}: Case {case['id'][:8]}... (Score: {case['score']:.3f})"):
 metadata = case.get("metadata", {})
 
 # Case details
 st.subheader("Case Details")
 col1, col2, col3 = st.columns(3)
 with col1:
 st.write(f"**Type:** {metadata.get('emergency_type', 'Unknown')}")
 with col2:
 st.write(f"**Urgency:** {metadata.get('urgency_level', 'Unknown')}")
 with col3:
 st.write(f"**Similarity:** {case['score']:.1%}")
 
 st.write(f"**Location:** {metadata.get('location', 'Unknown')}")
 st.write(f"**Description:**")
 st.text(metadata.get('description', 'No description')[:300] + "...")
 
 st.divider()
 
 # Evidence for this case
 st.subheader("Evidence")
 evidence_list = kb.search_evidence(case['id'], top_k=10)
 if evidence_list:
 st.write(f"Found {len(evidence_list)} piece(s) of evidence:")
 for j, ev in enumerate(evidence_list[:5], 1): # Show top 5
 ev_meta = ev.get("metadata", {})
 ev_type = ev_meta.get("evidence_type", "unknown")
 ev_desc = ev_meta.get("description", "No description")[:150]
 st.text(f"{j}. [{ev_type}] {ev_desc}...")
 else:
 st.text("No evidence found")
 
 st.divider()
 
 # Neo4j Knowledge Graph Context
 st.subheader("Knowledge Graph Context")
 try:
 graph_data = kb.get_case_knowledge_graph(case['id'])
 nodes = graph_data.get("nodes", [])
 edges = graph_data.get("edges", [])
 
 if nodes or edges:
 entity_nodes = [n for n in nodes if n.get("type") == "entity"]
 
 if entity_nodes:
 st.write("**Key Entities:**")
 for node in entity_nodes[:10]: # Show top 10
 st.text(f" • {node.get('label', 'Unknown')}")
 
 if edges:
 st.write("**Key Relationships:**")
 for edge in edges[:10]: # Show top 10
 from_node = next((n for n in nodes if n.get("id") == edge.get("from")), None)
 to_node = next((n for n in nodes if n.get("id") == edge.get("to")), None)
 if from_node and to_node:
 from_label = from_node.get("label", "?")
 to_label = to_node.get("label", "?")
 rel_type = edge.get("type", "RELATED")
 st.text(f" {from_label} --[{rel_type}]--> {to_label}")
 else:
 st.text("No knowledge graph data available")
 except Exception as e:
 st.text(f"Could not load knowledge graph: {e}")
 else:
 st.warning("No similar cases found. Try adjusting your search parameters.")
 
 except Exception as e:
 st.error(f"Error searching for similar cases: {e}")
 logger.error(f"Query error: {e}", exc_info=True)
 else:
 st.info("No active case. Start a case to query similar cases.")
 
 # Footer
 st.divider()
 st.caption("PoliSpace - Powered by Qdrant, Neo4j, LangGraph, and Jina Embeddings v4 | Emergency Response Automation System")


if __name__ == "__main__":
 main()
