/**
 * Case detail page with tabs
 */

"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useCase } from "@/hooks/useCase";
import { useChat } from "@/hooks/useChat";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { ErrorMessage } from "@/components/ui/ErrorMessage";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { MarkdownText } from "@/components/ui/MarkdownText";
import { ChatInterface } from "@/components/chat/ChatInterface";
import { VoiceAgentInterface } from "@/components/voice/VoiceAgentInterface";
import { EvidenceUploadForm } from "@/components/evidence/EvidenceUploadForm";
import { EvidenceList } from "@/components/evidence/EvidenceList";
import { ResourceDisplay } from "@/components/cases/ResourceDisplay";
import { KnowledgeGraph } from "@/components/graph/KnowledgeGraph";
import {
 submitEvidence,
 downloadEvidenceFile,
 getEvidenceList,
 getInvestigationUpdates,
 getCaseKnowledgeGraph,
 getAllKnowledgeGraph,
 getCaseSummary,
 getSimilarCases,
 searchSimilarCases,
} from "@/services/api";
import {
 getEmergencyTypeColor,
 getUrgencyLevelColor,
 formatTimestamp,
} from "@/lib/utils";
import {
 EvidenceType,
 EvidenceResponse,
 InvestigationUpdateResponse,
 KnowledgeGraphResponse,
 Role,
 SimilarCaseResponse,
 SearchResultCaseResponse,
 SearchSimilarCasesResponse,
 EmergencyType,
 UrgencyLevel,
 VoiceDispatchPayload,
} from "@/lib/types";

type Tab =
 | "chat"
 | "voice"
 | "summary"
 | "evidence"
 | "investigation"
 | "actions"
 | "graph"
 | "query";

export default function CaseDetailPage() {
 const params = useParams();
 const router = useRouter();
 const caseId = params.caseId as string;

 const { caseState, loading, error, refresh } = useCase(caseId);
 const chat = useChat(caseId);

 const [activeTab, setActiveTab] = useState<Tab>("chat");
 const [evidenceList, setEvidenceList] = useState<EvidenceResponse[]>([]);
 const [investigationUpdates, setInvestigationUpdates] = useState<InvestigationUpdateResponse[]>([]);
 const [knowledgeGraph, setKnowledgeGraph] = useState<KnowledgeGraphResponse | null>(null);
 const [tabLoading, setTabLoading] = useState(false);
 const [graphScope, setGraphScope] = useState<"current" | "all">("current");
 const [selectedRole, setSelectedRole] = useState<Role>(Role.DISPATCHER);
 const [summaryText, setSummaryText] = useState<string>("");
 const [summaryLoading, setSummaryLoading] = useState(false);
 const [similarPreview, setSimilarPreview] = useState<SimilarCaseResponse[]>([]);
 const [queryResults, setQueryResults] = useState<SearchResultCaseResponse[]>([]);
 const [queryLoading, setQueryLoading] = useState(false);
 const [queryUseSinkhorn, setQueryUseSinkhorn] = useState(true);
 const [queryTopK, setQueryTopK] = useState(5);
 const [queryEmergencyType, setQueryEmergencyType] = useState<string>("");
 const [queryUrgency, setQueryUrgency] = useState<string>("");

 const fetchSummaryData = async (roleParam: Role = selectedRole) => {
 setSummaryLoading(true);
 const summary = await getCaseSummary(caseId, roleParam);
 setSummaryText(summary.summary);
 const similar = await getSimilarCases(caseId, 3);
 setSimilarPreview(similar.cases || []);
 setSummaryLoading(false);
 };

 // Load tab-specific data
 const loadTabData = async (tab: Tab) => {
 if (!caseId) return;
 
 setTabLoading(true);
 try {
 if (tab === "evidence" && evidenceList.length === 0) {
 const evidence = await getEvidenceList(caseId);
 setEvidenceList(evidence);
 } else if (tab === "investigation" && investigationUpdates.length === 0) {
 const updates = await getInvestigationUpdates(caseId);
 setInvestigationUpdates(updates);
 } else if (tab === "graph") {
 const graph =
 graphScope === "all"
 ? await getAllKnowledgeGraph()
 : await getCaseKnowledgeGraph(caseId);
 setKnowledgeGraph(graph);
 } else if (tab === "summary") {
 await fetchSummaryData();
 } else if (tab === "query" && queryResults.length === 0) {
 await handleQuerySearch();
 }
 } catch (err) {
 console.error("Failed to load tab data:", err);
 } finally {
 setTabLoading(false);
 }
 };

 const handleTabChange = (tab: Tab) => {
 setActiveTab(tab);
 loadTabData(tab);
 };

 const handleEvidenceSubmit = async (
 type: EvidenceType,
 description: string,
 file?: File
 ) => {
 await submitEvidence(caseId, type, description, file);
 // Refresh evidence list
 const evidence = await getEvidenceList(caseId);
 setEvidenceList(evidence);
 refresh();
 };

 const handleDownloadEvidence = async (evidenceId: string) => {
 try {
 const blob = await downloadEvidenceFile(evidenceId);
 const url = window.URL.createObjectURL(blob);
 const a = document.createElement("a");
 a.href = url;
 a.download = `evidence-${evidenceId}`;
 document.body.appendChild(a);
 a.click();
 window.URL.revokeObjectURL(url);
 document.body.removeChild(a);
 } catch (err) {
 console.error("Failed to download evidence:", err);
 }
 };

 const handleQuerySearch = async () => {
 setQueryLoading(true);
 try {
 const filters: Record<string, string> = {};
 if (queryEmergencyType) filters.emergency_type = queryEmergencyType;
 if (queryUrgency) filters.urgency_level = queryUrgency;

 const payload = {
 use_sinkhorn: queryUseSinkhorn,
 top_k: queryTopK,
 filters: Object.keys(filters).length ? filters : undefined,
 };
 const res: SearchSimilarCasesResponse = await searchSimilarCases(caseId, payload);
 setQueryResults(res.results || []);
 } catch (err) {
 console.error("Failed to search similar cases:", err);
 setQueryResults([]);
 } finally {
 setQueryLoading(false);
 }
 };

 if (loading) {
 return (
 <div className="flex justify-center items-center min-h-screen">
 <LoadingSpinner size="lg" />
 </div>
 );
 }

 if (error || !caseState) {
 return (
 <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
 <ErrorMessage message={error || "Case not found"} onRetry={refresh} />
 </div>
 );
 }

 return (
 <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
 {/* Header */}
 <div className="mb-6">
 <div className="flex items-center justify-between mb-4">
 <div className="flex items-center space-x-4">
 <Button onClick={() => router.push("/")} variant="ghost">
 ← Back
 </Button>
 <h1 className="text-3xl font-bold text-gray-100">
 Case {caseState.case_id.slice(0, 8)}...
 </h1>
 </div>
 <Button onClick={refresh} variant="secondary">
 Refresh
 </Button>
 </div>

 <div className="flex flex-wrap gap-2">
 {caseState.emergency_type && (
 <Badge className={getEmergencyTypeColor(caseState.emergency_type)}>
 {caseState.emergency_type}
 </Badge>
 )}
 {caseState.urgency_level && (
 <Badge className={getUrgencyLevelColor(caseState.urgency_level)}>
 {caseState.urgency_level}
 </Badge>
 )}
 {caseState.location && (
 <Badge variant="info">{caseState.location}</Badge>
 )}
 <Badge variant="default">
 Status: {caseState.call_status}
 </Badge>
 </div>

 {caseState.created_at && (
 <p className="mt-2 text-sm text-gray-400">
 Created: {formatTimestamp(caseState.created_at)}
 </p>
 )}
 </div>

 {/* Tabs */}
 <div className="border-b border-red-900/30 mb-6">
 <nav className="-mb-px flex space-x-8 overflow-x-auto">
 {[
 { id: "chat" as Tab, name: "Chat", icon: "" },
 { id: "voice" as Tab, name: "Voice", icon: "" },
 { id: "summary" as Tab, name: "Summary", icon: "" },
 { id: "evidence" as Tab, name: "Evidence", icon: "" },
 { id: "investigation" as Tab, name: "Investigation", icon: "" },
 { id: "actions" as Tab, name: "Actions & Resources", icon: "" },
 { id: "graph" as Tab, name: "Knowledge Graph", icon: "" },
 { id: "query" as Tab, name: "Query Cases", icon: "" },
 ].map((tab) => (
 <button
 key={tab.id}
 onClick={() => handleTabChange(tab.id)}
 className={`
 flex items-center py-4 px-1 border-b-2 font-medium text-sm whitespace-nowrap
 ${
 activeTab === tab.id
 ? "border-red-500 text-red-400"
 : "border-transparent text-gray-400 hover:text-gray-300 hover:border-gray-600"
 }
 `}
 >
 {tab.name}
 </button>
 ))}
 </nav>
 </div>

 {/* Tab Content */}
 <div className="bg-gradient-to-br from-gray-900/90 to-gray-800/90 rounded-lg shadow-lg shadow-red-900/10 border border-red-900/30 backdrop-blur-sm">
 {activeTab === "chat" && (
 <div className="h-[600px]">
 <ChatInterface
 messages={chat.messages}
 callStatus={chat.callStatus}
 isThinking={chat.isThinking}
 onStartCall={chat.startCall}
 onSendMessage={chat.sendMessage}
 onEndCall={chat.endCall}
 messagesEndRef={chat.messagesEndRef}
 />
 </div>
 )}

 {activeTab === "voice" && (
 <div className="h-[600px]">
 <VoiceAgentInterface 
 caseId={caseId}
 onDispatch={(payload: VoiceDispatchPayload) => {
 console.log('Voice dispatch triggered:', payload);
 // Refresh case state after dispatch
 refresh();
 }}
 />
 </div>
 )}

 {activeTab === "summary" && (
 <div className="p-6 space-y-4">
 <div className="flex flex-wrap items-center gap-4">
 <div className="space-x-2">
 <span className="text-sm text-gray-400">Role</span>
 <select
 value={selectedRole}
 onChange={(e) => {
 const nextRole = e.target.value as Role;
 setSelectedRole(nextRole);
 fetchSummaryData(nextRole);
 }}
 className="rounded border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-2 py-1 text-sm"
 >
 {Object.values(Role).map((r) => (
 <option key={r} value={r}>
 {r.replace("_", " ").toLowerCase()}
 </option>
 ))}
 </select>
 </div>
 <Button size="sm" onClick={() => loadTabData("summary")}>
 Refresh Summary
 </Button>
 </div>
 {summaryLoading ? (
 <div className="flex justify-center py-8">
 <LoadingSpinner />
 </div>
 ) : summaryText ? (
 <pre className="whitespace-pre-wrap text-sm bg-gray-900/90 p-4 rounded border border-red-900/30">
 {summaryText}
 </pre>
 ) : (
 <div className="text-gray-400">Summary not available yet.</div>
 )}

 <div className="border-t border-red-900/30 pt-4">
 <div className="flex items-center justify-between mb-2">
 <h4 className="text-lg font-semibold">Similar Cases</h4>
 <Button size="sm" variant="secondary" onClick={() => loadTabData("summary")}>
 Refresh
 </Button>
 </div>
 {similarPreview.length === 0 ? (
 <div className="text-gray-400">No similar cases yet.</div>
 ) : (
 <div className="space-y-3">
 {similarPreview.map((c, idx) => (
 <div
 key={idx}
 className="border border-red-900/30 rounded-lg p-3 text-sm space-y-1"
 >
 <div className="flex items-center justify-between">
 <div className="font-semibold">Case {c.id?.slice(0, 8)}...</div>
 <Badge variant="info">Score {(c.score ?? 0).toFixed(2)}</Badge>
 </div>
 <div className="text-gray-600 dark:text-gray-300">
 Type: {(c.metadata?.emergency_type as string) || "unknown"} · Urgency:{" "}
 {(c.metadata?.urgency_level as string) || "unknown"}
 </div>
 {c.metadata?.location ? (
 <div className="text-gray-400">
 Location: {String(c.metadata.location)}
 </div>
 ) : null}
 </div>
 ))}
 </div>
 )}
 </div>
 </div>
 )}

 {activeTab === "evidence" && (
 <div className="p-6">
 <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
 <div className="lg:col-span-2">
 <h3 className="text-lg font-semibold mb-4">Evidence List</h3>
 {tabLoading ? (
 <div className="flex justify-center py-8">
 <LoadingSpinner />
 </div>
 ) : (
 <EvidenceList
 evidence={evidenceList.length > 0 ? evidenceList : caseState.evidence_collected}
 onDownload={handleDownloadEvidence}
 />
 )}
 </div>
 <div>
 <h3 className="text-lg font-semibold mb-4">Submit Evidence</h3>
 <EvidenceUploadForm onSubmit={handleEvidenceSubmit} />
 </div>
 </div>
 </div>
 )}

 {activeTab === "investigation" && (
 <div className="p-6">
 <h3 className="text-lg font-semibold mb-4">Investigation Updates</h3>
 {tabLoading ? (
 <div className="flex justify-center py-8">
 <LoadingSpinner />
 </div>
 ) : investigationUpdates.length > 0 || caseState.investigation_updates.length > 0 ? (
 <div className="space-y-4">
 {(investigationUpdates.length > 0 ? investigationUpdates : caseState.investigation_updates).map((update, index) => (
 <div
 key={index}
 className="border border-red-900/30 rounded-lg p-4"
 >
 <div className="flex items-start justify-between mb-2">
 <h4 className="font-semibold">{update.investigator}</h4>
 {update.confidence !== undefined && (
 <Badge variant="info">
 Confidence: {(update.confidence * 100).toFixed(0)}%
 </Badge>
 )}
 </div>
 <MarkdownText text={update.findings} className="text-sm text-gray-300 mb-2" />
 <p className="text-xs text-gray-400">
 {formatTimestamp(update.timestamp)}
 </p>
 </div>
 ))}
 </div>
 ) : (
 <div className="text-center py-8 text-gray-400">
 No investigation updates yet
 </div>
 )}
 </div>
 )}

 {activeTab === "actions" && (
 <div className="p-6">
 <h3 className="text-lg font-semibold mb-4">Allocated Resources</h3>
 <ResourceDisplay resources={caseState.resources_allocated} />

 {caseState.authorities_alerted.length > 0 && (
 <div className="mt-8">
 <h3 className="text-lg font-semibold mb-4">Authorities Alerted</h3>
 <div className="flex flex-wrap gap-2">
 {caseState.authorities_alerted.map((authority, index) => (
 <Badge key={index} variant="warning">
 {authority}
 </Badge>
 ))}
 </div>
 </div>
 )}

 {caseState.actions_taken.length > 0 && (
 <div className="mt-8">
 <h3 className="text-lg font-semibold mb-4">Actions Taken</h3>
 <div className="space-y-3">
 {caseState.actions_taken.map((action, index) => (
 <div
 key={index}
 className="border border-red-900/30 rounded-lg p-3 text-sm"
 >
 <div className="font-semibold">{action.agent}</div>
 <div className="text-gray-300">{action.action}</div>
 <div className="text-xs text-gray-400">
 {formatTimestamp(action.timestamp)}
 </div>
 </div>
 ))}
 </div>
 </div>
 )}

 {caseState.alerts.length > 0 && (
 <div className="mt-8">
 <h3 className="text-lg font-semibold mb-4">Alerts</h3>
 <div className="space-y-2">
 {caseState.alerts.map((alert, index) => (
 <div
 key={index}
 className="border border-red-900/30 rounded-lg p-3 text-sm"
 >
 <div className="flex items-center justify-between">
 <span className="font-semibold">{alert.type}</span>
 <Badge variant="warning">{alert.severity}</Badge>
 </div>
 <div className="text-gray-300 mt-1">{alert.message}</div>
 </div>
 ))}
 </div>
 </div>
 )}
 </div>
 )}

 {activeTab === "graph" && (
 <div className="p-6">
 <h3 className="text-lg font-semibold mb-4">Knowledge Graph</h3>
 <div className="flex items-center gap-4 mb-4">
 <label className="flex items-center gap-2 text-sm text-gray-400">
 <input
 type="radio"
 value="current"
 checked={graphScope === "current"}
 onChange={() => {
 setGraphScope("current");
 loadTabData("graph");
 }}
 />
 Current Case
 </label>
 <label className="flex items-center gap-2 text-sm text-gray-400">
 <input
 type="radio"
 value="all"
 checked={graphScope === "all"}
 onChange={() => {
 setGraphScope("all");
 loadTabData("graph");
 }}
 />
 All Cases
 </label>
 </div>
 {tabLoading ? (
 <div className="flex justify-center py-8">
 <LoadingSpinner />
 </div>
 ) : knowledgeGraph ? (
 <KnowledgeGraph graph={knowledgeGraph} />
 ) : (
 <div className="text-center py-8 text-gray-400">
 No graph data available
 </div>
 )}
 </div>
 )}

 {activeTab === "query" && (
 <div className="p-6 space-y-4">
 <h3 className="text-lg font-semibold">Search Similar Cases</h3>
 <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
 <div className="flex items-center gap-2">
 <input
 type="checkbox"
 checked={queryUseSinkhorn}
 onChange={(e) => setQueryUseSinkhorn(e.target.checked)}
 />
 <span className="text-sm">Use Sinkhorn (multi-evidence)</span>
 </div>
 <div className="flex items-center gap-2">
 <span className="text-sm">Top K</span>
 <input
 type="number"
 min={1}
 max={10}
 value={queryTopK}
 onChange={(e) => setQueryTopK(Number(e.target.value))}
 className="w-20 rounded border border-gray-300 dark:border-gray-700 px-2 py-1 text-sm"
 />
 </div>
 <div className="flex items-center gap-2">
 <span className="text-sm">Emergency Type</span>
 <select
 value={queryEmergencyType}
 onChange={(e) => setQueryEmergencyType(e.target.value)}
 className="flex-1 rounded border border-gray-300 dark:border-gray-700 px-2 py-1 text-sm"
 >
 <option value="">No filter</option>
 {Object.values(EmergencyType).map((t) => (
 <option key={t} value={t}>
 {t}
 </option>
 ))}
 </select>
 </div>
 <div className="flex items-center gap-2">
 <span className="text-sm">Urgency</span>
 <select
 value={queryUrgency}
 onChange={(e) => setQueryUrgency(e.target.value)}
 className="flex-1 rounded border border-gray-300 dark:border-gray-700 px-2 py-1 text-sm"
 >
 <option value="">No filter</option>
 {Object.values(UrgencyLevel).map((u) => (
 <option key={u} value={u}>
 {u}
 </option>
 ))}
 </select>
 </div>
 </div>
 <div className="flex items-center gap-3">
 <Button size="sm" onClick={handleQuerySearch} disabled={queryLoading}>
 {queryLoading ? "Searching..." : "Search"}
 </Button>
 <span className="text-sm text-gray-400">
 Multi-evidence search with Sinkhorn mirrors the Streamlit Query tab.
 </span>
 </div>

 {queryLoading ? (
 <div className="flex justify-center py-8">
 <LoadingSpinner />
 </div>
 ) : queryResults.length === 0 ? (
 <div className="text-gray-400">No results yet.</div>
 ) : (
 <div className="space-y-4">
 {queryResults.map((result, idx) => (
 <div
 key={idx}
 className="border border-red-900/30 rounded-lg p-4 space-y-2"
 >
 <div className="flex items-center justify-between">
 <div className="font-semibold">Case {result.case.id.slice(0, 8)}...</div>
 <Badge variant="info">Score {(result.case.score ?? 0).toFixed(3)}</Badge>
 </div>
 <div className="text-sm text-gray-300">
 Type: {(result.case.metadata?.emergency_type as string) || "unknown"} · Urgency:{" "}
 {(result.case.metadata?.urgency_level as string) || "unknown"}
 </div>
 {result.evidence?.length ? (
 <div className="text-sm text-gray-400">
 Evidence ({result.evidence.length}):
 <ul className="list-disc ml-5">
 {result.evidence.slice(0, 5).map((ev, i) => (
 <li key={i}>
 [{ev.type}] {ev.description.slice(0, 120)}
 </li>
 ))}
 </ul>
 </div>
 ) : null}
 {result.graph_context && (
 <div className="text-xs text-gray-400">
 Graph context: {result.graph_context.nodes.length} nodes / {result.graph_context.edges.length} edges
 </div>
 )}
 </div>
 ))}
 </div>
 )}
 </div>
 )}
 </div>
 </div>
 );
}
