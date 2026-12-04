"use client";

import * as React from "react";
import { Award, BookOpen, CheckCircle2, GraduationCap, RefreshCw } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  learningApi,
  type LearningModuleRecord,
  type LearningModulesResponse,
  type QuizSubmitResponse,
} from "@/lib/api";

export default function MinorLearningPage() {
  const { activeWorkspace } = useAuth();
  const [data, setData] = React.useState<LearningModulesResponse | null>(null);
  const [selectedSlug, setSelectedSlug] = React.useState<string>("understanding-money");
  const [answers, setAnswers] = React.useState<Record<string, number>>({});
  const [quizResult, setQuizResult] = React.useState<QuizSubmitResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || !["minor", "parent"].includes(activeWorkspace.workspace_type)) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await learningApi.getModules(activeWorkspace.id);
      setData(res);
      if (res.summary.next_recommended_slug) {
        setSelectedSlug((prev) => prev || res.summary.next_recommended_slug || "understanding-money");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load learning modules.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && !["minor", "parent"].includes(activeWorkspace.workspace_type)) {
    return (
      <WorkspaceRestrictedCard
        title="Minor Financial Learning"
        allowedWorkspaces={["minor", "parent"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const activeModule: LearningModuleRecord | undefined =
    data?.modules.find((m) => m.slug === selectedSlug) || data?.modules[0];

  async function handleSubmitQuiz(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !activeModule) return;
    const orderedAnswers = activeModule.quiz.map((q) => answers[q.id]);
    if (orderedAnswers.some((v) => v === undefined)) {
      setError("Please select an answer for every question before submitting.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await learningApi.submitQuiz(activeWorkspace.id, activeModule.slug, orderedAnswers);
      setQuizResult(res);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to score quiz.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <GraduationCap className="h-6 w-6 text-primary" />
            Financial Learning Center
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Interactive budgeting, digital payment safety, scam defense, and savings literacy with deterministic quizzes.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive">{error}</Card>
      )}

      {loading && !data ? (
        <Skeleton className="h-72 w-full" />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Completed Modules</p>
              <p className="text-2xl font-bold">
                {data.summary.completed_modules} / {data.summary.total_modules}
              </p>
              <p className="text-[11px] text-muted-foreground">{data.summary.completion_pct}% complete</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Average Quiz Score</p>
              <p className="text-2xl font-bold text-emerald-600">{data.summary.average_score_pct}%</p>
              <p className="text-[11px] text-muted-foreground">Deterministic verified scoring</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Achievements Unlocked</p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {data.achievements.map((ach) => (
                  <Badge key={ach.id} variant={ach.unlocked ? "income" : "outline"}>
                    <Award className="h-3 w-3 mr-1" />
                    {ach.title}
                  </Badge>
                ))}
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="p-4 space-y-2 lg:col-span-1">
              <h2 className="text-sm font-semibold mb-2">10 Literacy Modules</h2>
              <div className="space-y-1.5">
                {data.modules.map((m) => (
                  <button
                    key={m.slug}
                    type="button"
                    onClick={() => {
                      setSelectedSlug(m.slug);
                      setQuizResult(null);
                      setAnswers({});
                    }}
                    className={`w-full text-left p-2.5 rounded-lg border text-xs flex items-center justify-between gap-2 ${
                      activeModule?.slug === m.slug
                        ? "border-primary bg-primary/5"
                        : "hover:bg-muted/40"
                    }`}
                  >
                    <div>
                      <p className="font-semibold">
                        {m.order}. {m.title}
                      </p>
                      <p className="text-[11px] text-muted-foreground">{m.reading_minutes} min lesson</p>
                    </div>
                    {m.progress.completed ? (
                      <Badge variant="income">
                        <CheckCircle2 className="h-3 w-3 mr-1" /> {m.progress.score_pct}%
                      </Badge>
                    ) : (
                      <Badge variant="outline">Start</Badge>
                    )}
                  </button>
                ))}
              </div>
            </Card>

            {activeModule && (
              <Card className="p-5 lg:col-span-2 space-y-5">
                <div className="space-y-1.5 border-b pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant="upi">Lesson {activeModule.order} of 10</Badge>
                    <span className="text-xs text-muted-foreground">
                      Attempts: {activeModule.progress.attempts} · Best: {activeModule.progress.score_pct}%
                    </span>
                  </div>
                  <h2 className="text-lg font-bold">{activeModule.title}</h2>
                  <p className="text-xs text-muted-foreground">{activeModule.summary}</p>
                </div>

                <div className="space-y-2 text-xs">
                  <p className="font-semibold flex items-center gap-1.5">
                    <BookOpen className="h-4 w-4 text-primary" /> Core Lesson Concepts
                  </p>
                  <ul className="list-disc pl-5 space-y-1.5">
                    {activeModule.lesson_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                  <div className="p-3 rounded-lg bg-primary/5 border border-primary/20 mt-3">
                    <strong>Key Takeaway:</strong> {activeModule.key_takeaway}
                  </div>
                </div>

                <form onSubmit={handleSubmitQuiz} className="space-y-4 border-t pt-4">
                  <h3 className="text-sm font-semibold">Interactive Knowledge Check</h3>
                  {activeModule.quiz.map((q, qIdx) => {
                    const feedback = quizResult?.question_results.find((r) => r.question_id === q.id);
                    return (
                      <div key={q.id} className="p-3.5 rounded-lg border space-y-2 text-xs">
                        <p className="font-medium">
                          {qIdx + 1}. {q.question}
                        </p>
                        <div className="space-y-1.5">
                          {q.options.map((opt, optIdx) => (
                            <label key={optIdx} className="flex items-center gap-2 cursor-pointer">
                              <input
                                type="radio"
                                name={`q-${q.id}`}
                                checked={answers[q.id] === optIdx}
                                onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: optIdx }))}
                              />
                              <span>{opt}</span>
                            </label>
                          ))}
                        </div>
                        {feedback && (
                          <div
                            className={`p-2 rounded text-[11px] ${
                              feedback.is_correct
                                ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                                : "bg-amber-500/10 text-amber-700 dark:text-amber-300"
                            }`}
                          >
                            <strong>{feedback.is_correct ? "Correct!" : "Review:"}</strong> {feedback.explanation}
                          </div>
                        )}
                      </div>
                    );
                  })}

                  {activeWorkspace?.workspace_type === "minor" && (
                    <Button type="submit" disabled={submitting}>
                      {submitting ? "Scoring..." : "Submit Quiz Answers"}
                    </Button>
                  )}
                </form>

                {quizResult && (
                  <Card className="p-4 border-emerald-500/40 bg-emerald-500/5 text-xs">
                    Score: <strong>{quizResult.score_pct}%</strong> ({quizResult.correct_answers}/
                    {quizResult.total_questions} correct) —{" "}
                    {quizResult.passed ? "Module marked completed!" : "Try again to pass (50%+ required)."}
                  </Card>
                )}
              </Card>
            )}
          </div>

          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold">Financial Glossary</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
              {data.glossary.map((g) => (
                <div key={g.term} className="p-3 rounded-lg border space-y-1">
                  <p className="font-semibold">{g.term}</p>
                  <p className="text-muted-foreground">{g.definition}</p>
                </div>
              ))}
            </div>
          </Card>
        </>
      ) : null}
    </div>
  );
}
