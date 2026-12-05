"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Archive,
  ArrowRight,
  Bot,
  MessageSquarePlus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import {
  ApiError,
  assistantApi,
  type AssistantChatResponse,
  type AssistantConversationSummary,
  type AssistantStatusResponse,
} from "@/lib/api";

interface ChatTurn {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  structured?: AssistantChatResponse | null;
}

const CHART_COLORS = ["#10b981", "#6366f1", "#f43f5e", "#f59e0b"];

export default function AssistantPage() {
  const { activeWorkspace } = useAuth();
  const [status, setStatus] = React.useState<AssistantStatusResponse | null>(null);
  const [greeting, setGreeting] = React.useState("");
  const [suggestions, setSuggestions] = React.useState<string[]>([]);
  const [conversations, setConversations] = React.useState<AssistantConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = React.useState<string | null>(null);
  const [turns, setTurns] = React.useState<ChatTurn[]>([]);
  const [prompt, setPrompt] = React.useState("");
  const [allowExternalAi, setAllowExternalAi] = React.useState(true);
  const [loading, setLoading] = React.useState(true);
  const [sending, setSending] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = React.useState<string | null>(null);

  const loadBootstrap = React.useCallback(async () => {
    if (!activeWorkspace) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [stRes, sgRes, convRes] = await Promise.all([
        assistantApi.getStatus(activeWorkspace.id),
        assistantApi.getSuggestions(activeWorkspace.id),
        assistantApi.listConversations(activeWorkspace.id),
      ]);
      setStatus(stRes);
      setGreeting(sgRes.greeting);
      setSuggestions(sgRes.suggestions);
      setConversations(convRes.conversations);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to initialize AI Assistant.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    setActiveConvId(null);
    setTurns([]);
    void loadBootstrap();
  }, [loadBootstrap]);

  async function selectConversation(convId: string) {
    if (!activeWorkspace) return;
    setError(null);
    try {
      const detail = await assistantApi.getConversationDetail(activeWorkspace.id, convId);
      setActiveConvId(convId);
      setTurns(
        detail.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          structured: m.structured_response ?? null,
        }))
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load conversation.");
    }
  }

  async function handleNewConversation() {
    if (!activeWorkspace) return;
    setActiveConvId(null);
    setTurns([]);
    setError(null);
  }

  async function handleArchive(convId: string) {
    if (!activeWorkspace) return;
    try {
      await assistantApi.archiveConversation(activeWorkspace.id, convId);
      if (activeConvId === convId) {
        setActiveConvId(null);
        setTurns([]);
      }
      await loadBootstrap();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to archive conversation.");
    }
  }

  async function handleDelete(convId: string) {
    if (!activeWorkspace) return;
    try {
      await assistantApi.deleteConversation(activeWorkspace.id, convId);
      if (activeConvId === convId) {
        setActiveConvId(null);
        setTurns([]);
      }
      await loadBootstrap();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to delete conversation.");
    }
  }

  async function sendMessage(textToSend: string) {
    const trimmed = textToSend.trim();
    if (!activeWorkspace || !trimmed || sending) return;
    setSending(true);
    setError(null);
    setLastFailedPrompt(null);

    const tempId = `user-${Date.now()}`;
    setTurns((prev) => [...prev, { id: tempId, role: "user", content: trimmed }]);
    setPrompt("");

    try {
      const res = await assistantApi.chat(activeWorkspace.id, {
        message: trimmed,
        conversation_id: activeConvId,
        allow_external_ai: allowExternalAi,
      });
      setActiveConvId(res.conversation_id);
      setTurns((prev) => [
        ...prev,
        {
          id: res.message_id,
          role: "assistant",
          content: res.answer,
          structured: res,
        },
      ]);
      const convRes = await assistantApi.listConversations(activeWorkspace.id);
      setConversations(convRes.conversations);
    } catch (err) {
      setLastFailedPrompt(trimmed);
      setError(err instanceof ApiError ? err.detail : "Failed to get response from FinSight AI.");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bot className="h-6 w-6 text-primary" />
            FinSight Multi-Agent AI Assistant
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Grounded Q&amp;A across Personal, Minor, Parent, and Business workspaces using verified FinSight analytics &amp; Gemini reasoning.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {status && (
            <Badge variant={status.available ? "income" : "warning"}>
              {status.available ? `Gemini Live · ${status.agents_count} Agents` : "Deterministic Fallback"}
            </Badge>
          )}
          <Badge variant="upi">
            <ShieldCheck className="h-3 w-3 mr-1" /> Read-Only Safe Mode
          </Badge>
          <Button variant="outline" size="sm" onClick={() => void loadBootstrap()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Status
          </Button>
        </div>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive flex items-center justify-between gap-2">
          <span>{error}</span>
          {lastFailedPrompt && (
            <Button size="sm" variant="outline" onClick={() => void sendMessage(lastFailedPrompt)}>
              Retry
            </Button>
          )}
        </Card>
      )}

      {loading && !status ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
          <Card className="p-4 space-y-3 lg:col-span-1 h-fit">
            <Button className="w-full" size="sm" onClick={() => void handleNewConversation()}>
              <MessageSquarePlus className="h-3.5 w-3.5 mr-1.5" /> New Conversation
            </Button>
            <label className="flex items-center gap-2 text-[11px] text-muted-foreground border rounded-md p-2">
              <input
                type="checkbox"
                checked={allowExternalAi}
                onChange={(e) => setAllowExternalAi(e.target.checked)}
              />
              Allow sanitized Gemini synthesis
            </label>
            <div className="space-y-1.5 pt-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Conversation History
              </p>
              {conversations.length === 0 ? (
                <p className="text-xs text-muted-foreground py-3">No saved conversations yet.</p>
              ) : (
                <div className="space-y-1.5 max-h-80 overflow-y-auto">
                  {conversations.map((c) => (
                    <div
                      key={c.id}
                      className={`p-2 rounded-md border text-xs flex items-center justify-between gap-1.5 cursor-pointer ${
                        activeConvId === c.id ? "border-primary bg-primary/5" : "hover:bg-muted/40"
                      }`}
                    >
                      <button
                        type="button"
                        className="text-left truncate flex-1 font-medium"
                        onClick={() => void selectConversation(c.id)}
                      >
                        {c.title}
                      </button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-6 w-6 p-0"
                        title="Archive"
                        onClick={() => void handleArchive(c.id)}
                      >
                        <Archive className="h-3 w-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-6 w-6 p-0"
                        title="Delete"
                        onClick={() => void handleDelete(c.id)}
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </Card>

          <Card className="p-5 lg:col-span-3 flex flex-col justify-between min-h-[540px] space-y-4">
            <div className="space-y-4 overflow-y-auto max-h-[600px] pr-1">
              {turns.length === 0 ? (
                <div className="py-8 space-y-5">
                  <div className="space-y-1.5">
                    <Badge variant="secondary">Workspace: {activeWorkspace?.workspace_type?.toUpperCase()}</Badge>
                    <h2 className="text-lg font-semibold flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-primary" /> How can FinSight help today?
                    </h2>
                    <p className="text-xs text-muted-foreground">{greeting}</p>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {suggestions.map((q) => (
                      <Button
                        key={q}
                        variant="outline"
                        size="sm"
                        className="justify-start h-auto py-2.5 px-3 text-left text-xs whitespace-normal"
                        onClick={() => void sendMessage(q)}
                      >
                        {q}
                      </Button>
                    ))}
                  </div>
                </div>
              ) : (
                turns.map((turn) => (
                  <div
                    key={turn.id}
                    className={`flex flex-col ${turn.role === "user" ? "items-end" : "items-start"} space-y-2`}
                  >
                    <div
                      className={`rounded-lg px-4 py-3 text-xs max-w-[92%] whitespace-pre-wrap ${
                        turn.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "bg-muted/50 border space-y-3 w-full"
                      }`}
                    >
                      <p className="leading-relaxed">{turn.content}</p>

                      {turn.structured && (
                        <div className="space-y-3 pt-2 border-t">
                          <div className="flex flex-wrap gap-1.5 items-center">
                            {turn.structured.agents_used.map((ag) => (
                              <Badge key={ag} variant="upi">
                                {ag}
                              </Badge>
                            ))}
                            <Badge variant={turn.structured.ai_provider_mode === "gemini" ? "income" : "warning"}>
                              {turn.structured.ai_provider_mode === "gemini"
                                ? turn.structured.model_used || "Gemini"
                                : "Deterministic Fallback"}
                            </Badge>
                          </div>

                          {turn.structured.warnings.length > 0 && (
                            <div className="p-2.5 rounded-md border border-amber-500/40 bg-amber-500/5 text-amber-700 dark:text-amber-300 flex items-start gap-2">
                              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                              <div className="space-y-0.5">
                                {turn.structured.warnings.map((w, idx) => (
                                  <p key={idx}>{w}</p>
                                ))}
                              </div>
                            </div>
                          )}

                          {turn.structured.evidence.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                              {turn.structured.evidence.map((ev, idx) => (
                                <div key={idx} className="p-2.5 rounded-md border bg-background">
                                  <p className="text-[10px] text-muted-foreground">{ev.label}</p>
                                  <p className="text-sm font-bold">{ev.value}</p>
                                  <p className="text-[10px] text-muted-foreground">{ev.source_tool}</p>
                                </div>
                              ))}
                            </div>
                          )}

                          {turn.structured.chart_data && turn.structured.chart_data.points.length > 0 && (
                            <div className="p-3 rounded-md border bg-background space-y-2">
                              <p className="text-[11px] font-semibold">{turn.structured.chart_data.title}</p>
                              <div className="h-48 w-full">
                                <ResponsiveContainer width="100%" height="100%">
                                  <LineChart data={turn.structured.chart_data.points}>
                                    <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.5} />
                                    <XAxis dataKey={turn.structured.chart_data.x_key} stroke={RECHARTS_AXIS_STROKE} tick={{ ...RECHARTS_TICK_STYLE, fontSize: 10 }} />
                                    <YAxis stroke={RECHARTS_AXIS_STROKE} tick={{ ...RECHARTS_TICK_STYLE, fontSize: 10 }} />
                                    <Tooltip contentStyle={RECHARTS_TOOLTIP_STYLE} />
                                    {turn.structured.chart_data.series.map((s, sIdx) => (
                                      <Line
                                        key={s.key}
                                        type="monotone"
                                        dataKey={s.key}
                                        name={s.label}
                                        stroke={CHART_COLORS[sIdx % CHART_COLORS.length]}
                                        strokeWidth={2}
                                        dot={false}
                                      />
                                    ))}
                                  </LineChart>
                                </ResponsiveContainer>
                              </div>
                            </div>
                          )}

                          {turn.structured.recommendations.length > 0 && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                              {turn.structured.recommendations.map((rec, idx) => (
                                <div key={idx} className="p-2.5 rounded-md border bg-background space-y-1">
                                  <p className="font-semibold">{rec.title}</p>
                                  <p className="text-[11px] text-muted-foreground">{rec.description}</p>
                                </div>
                              ))}
                            </div>
                          )}

                          {turn.structured.suggested_actions.length > 0 && (
                            <div className="flex flex-wrap gap-2">
                              {turn.structured.suggested_actions.map((act) => (
                                <Link key={act.route} href={act.route}>
                                  <Button size="sm" variant="outline" className="h-7 text-xs">
                                    {act.label} <ArrowRight className="h-3 w-3 ml-1" />
                                  </Button>
                                </Link>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}

              {sending && (
                <div className="p-3 rounded-lg border bg-muted/30 text-xs text-muted-foreground flex items-center gap-2">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-primary" />
                  Querying authorized financial agents and grounding response...
                </div>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage(prompt);
              }}
              className="flex gap-2 pt-3 border-t"
            >
              <Input
                placeholder={`Ask FinSight about your ${activeWorkspace?.workspace_type || "active"} finances...`}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                disabled={sending}
              />
              <Button type="submit" disabled={sending || !prompt.trim()}>
                <Send className="h-4 w-4 mr-1.5" /> Send
              </Button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
