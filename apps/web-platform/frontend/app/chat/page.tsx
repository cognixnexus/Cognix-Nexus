'use client';

import { FormEvent, useEffect, useState } from 'react';
import {
  Search,
  Sparkles,
  BookOpen,
  Loader2,
  Brain,
  BookmarkPlus,
  FileText,
} from 'lucide-react';
import { AppShell } from '@/components/layout/app-shell';
import { PageHeader, SectionCard } from '@/components/shared/cognix-primitives';
import {
  ApiBrainSearchResult,
  ApiBrainSoulStatus,
  getBrainSoulStatus,
  queryBrain,
  semanticBrainQuery,
  teachBrainMemory,
} from '@/lib/api';

const DEMO_RESULTS: ApiBrainSearchResult[] = [
  {
    chunk_id: 'chk-8821',
    chapter_id: 'ch-02',
    chapter_title: 'Attention Architectures in Latent Reasoning',
    book_title: 'The Master and His Emissary',
    sequence: 14,
    score: 0.942,
    content:
      'Left hemisphere attention operates through narrow-beam focus, isolating target tokens from surrounding context. Conversely, right hemisphere processing maintains continuous perceptual integration across the entire semantic space.',
  },
  {
    chunk_id: 'chk-4109',
    chapter_id: 'ch-05',
    chapter_title: 'High-Dimensional Vector Benchmarking',
    book_title: 'Designing Data-Intensive Applications',
    sequence: 32,
    score: 0.897,
    content:
      'Cosine distance calculated on normalized 1536-D Voyage-4 embeddings exhibits superior resilience against distance concentration effects compared to Euclidean metrics.',
  },
];

interface MatchedNote {
  note_id: string;
  title: string;
  content: string;
  note_type: string;
}

export default function BrainChatPage() {
  const [query, setQuery] = useState('');
  const [items, setItems] = useState<ApiBrainSearchResult[]>(DEMO_RESULTS);
  const [notes, setNotes] = useState<MatchedNote[]>([]);
  const [answer, setAnswer] = useState<string | null>(null);
  const [citations, setCitations] = useState<string[]>([]);
  const [soulActive, setSoulActive] = useState<boolean>(false);
  const [soulStatus, setSoulStatus] = useState<ApiBrainSoulStatus | null>(null);
  const [message, setMessage] = useState(
    'Sample preview shown. Ask a question across your saved books & notes, or type /teach key = rule to teach the Brain.',
  );
  const [hasSearched, setHasSearched] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [teaching, setTeaching] = useState(false);
  const [teachInput, setTeachInput] = useState('');
  const [teachNotice, setTeachNotice] = useState<string | null>(null);
  const [semantic, setSemantic] = useState(true);

  useEffect(() => {
    let active = true;
    getBrainSoulStatus()
      .then((status) => {
        if (active) setSoulStatus(status);
      })
      .catch(() => {
        /* fail-open before auth/quota reset */
      });
    return () => {
      active = false;
    };
  }, []);

  const handleTeach = async (rawText: string) => {
    const clean = rawText.trim();
    if (!clean) return;
    setTeaching(true);
    setErrorMessage(null);
    setTeachNotice(null);
    try {
      const res = await teachBrainMemory({ text: clean });
      setTeachNotice(res.message);
      setTeachInput('');
      getBrainSoulStatus()
        .then((status) => setSoulStatus(status))
        .catch(() => {});
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Unable to save Brain memory.');
    } finally {
      setTeaching(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;

    if (/^(\/teach|remember:|မှတ်ထား[:：]?)/i.test(trimmed)) {
      await handleTeach(trimmed);
      setQuery('');
      return;
    }

    setLoading(true);
    setHasSearched(true);
    setErrorMessage(null);
    setAnswer(null);
    setCitations([]);
    setNotes([]);

    try {
      if (semantic) {
        const response = await semanticBrainQuery(trimmed);
        setAnswer(response.answer || null);
        setCitations(response.citations || []);
        setSoulActive(Boolean(response.soul_active));
        setNotes(response.notes || []);
        setItems(
          response.items.map((item) => ({
            chunk_id: item.chunk_id,
            chapter_id: item.chapter_id,
            chapter_title: item.page_number ? `Page ${item.page_number}` : 'Semantic match',
            book_title: 'Brain Vault',
            sequence: item.sequence,
            score: Number((item.semantic_similarity ?? item.rrf_score).toFixed(4)),
            content: item.content,
          })),
        );
        setMessage(
          response.items.length > 0 || (response.notes?.length ?? 0) > 0 || response.answer
            ? response.message
            : 'No matching passages or saved notes found for this query yet.',
        );
      } else {
        const response = await queryBrain(trimmed);
        setItems(response.items);
        setMessage(response.items.length > 0 ? response.message : 'No matching passages found yet.');
      }
    } catch (err) {
      setItems([]);
      setErrorMessage(
        err instanceof Error ? err.message : 'Brain query failed — check backend/auth connectivity.',
      );
      setMessage('Query could not complete against the live backend.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Brain Query Studio"
        description="Unified Brain combining your taught Soul rules, saved notes, and uploaded book knowledge."
      />
      <div className="space-y-6">
        {/* Brain Soul Status & Teach Box */}
        <SectionCard
          title="Teach Your Brain (Permanent Rules & Notes)"
          description="Teach preferences (e.g. style = concise Burmese + English) or factual notes with zero extra AI quota."
          action={
            <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-400">
              <Brain className="h-3.5 w-3.5" />
              {soulStatus
                ? `${soulStatus.soul_file_entries ?? 0} Soul rules · ${soulStatus.total_syntheses ?? 0} syntheses`
                : 'Soul Memory Ready'}
            </span>
          }
        >
          <div className="space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                value={teachInput}
                onChange={(e) => setTeachInput(e.target.value)}
                placeholder="e.g. tone = direct Burmese & English OR Raft quorum requires N/2+1..."
                className="h-10 flex-1 rounded-xl border border-border/50 bg-background-elevated px-3.5 text-xs text-foreground placeholder:text-muted-foreground/50 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => void handleTeach(teachInput)}
                disabled={teaching || !teachInput.trim()}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 text-xs font-semibold text-cyan-400 hover:bg-cyan-500/20 disabled:opacity-50 shrink-0"
              >
                {teaching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <BookmarkPlus className="h-3.5 w-3.5" />}
                Save to Brain
              </button>
            </div>
            {teachNotice && (
              <p className="text-xs text-success" role="status">
                {teachNotice}
              </p>
            )}
          </div>
        </SectionCard>

        <SectionCard
          title="Unified Neural Retrieval & Synthesis"
          description="Combines Soul Rules + Saved Notes + Hybrid Vector/Lexical evidence immediately."
        >
          <form onSubmit={submit} className="space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground/60" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask your Brain anything, or start with /teach ..."
                  className="h-11 w-full rounded-xl border border-border/50 bg-background-elevated pl-10 pr-4 text-xs text-foreground placeholder:text-muted-foreground/50 focus-glow focus:outline-none transition-all"
                />
              </div>

              <div className="flex items-center gap-2">
                <label className="flex h-11 items-center gap-2 rounded-xl border border-border/50 bg-background-elevated px-3 text-xs text-muted-foreground cursor-pointer hover:border-cyan-500/30 transition-colors">
                  <input
                    type="checkbox"
                    checked={semantic}
                    onChange={(e) => setSemantic(e.target.checked)}
                    className="accent-cyan-400"
                  />
                  <span>Unified Soul + RRF</span>
                </label>

                <button
                  type="submit"
                  disabled={loading || teaching}
                  className="flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-xs font-semibold text-primary-foreground hover:bg-primary/90 disabled:opacity-50 transition-all shrink-0"
                >
                  {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  <span>{loading ? 'Thinking…' : 'Ask Brain'}</span>
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              <span className="text-[10px] uppercase font-mono text-muted-foreground/70 mr-1">Prompts:</span>
              {[
                'Attention architectures in latent reasoning',
                'Quorum consensus thresholds in Byzantine clusters',
                '/teach answer_language = Burmese with English key terms',
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => setQuery(suggestion)}
                  className="rounded-full border border-border/50 bg-background-elevated px-2.5 py-1 text-[11px] text-muted-foreground hover:border-cyan-500/30 hover:text-cyan-400 transition-colors"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </form>

          {errorMessage && (
            <div role="alert" className="mt-4 rounded-lg border border-warning/30 bg-warning/10 p-3 text-xs text-warning">
              {errorMessage}
            </div>
          )}

          <p className="mt-4 text-xs font-medium text-cyan-400 flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 animate-pulse" />
            {message}
          </p>
        </SectionCard>

        {answer && (
          <SectionCard
            title="Synthesized Answer"
            description="Generated from active Brain Soul rules, saved notes, and retrieved book passages."
            action={
              soulActive ? (
                <span className="rounded-full border border-success/30 bg-success/10 px-2.5 py-0.5 text-[10px] font-medium text-success">
                  Soul Active
                </span>
              ) : undefined
            }
          >
            <div className="space-y-3">
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">{answer}</p>
              {citations.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-2 border-t border-border/30">
                  {citations.map((cid) => (
                    <span
                      key={cid}
                      className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] text-cyan-400"
                    >
                      [{cid}]
                    </span>
                  ))}
                </div>
              )}
            </div>
          </SectionCard>
        )}

        {notes.length > 0 && (
          <div className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              Matched Brain Notes ({notes.length})
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {notes.map((n) => (
                <article key={n.note_id} className="rounded-xl border border-border/50 bg-background-surface/40 p-4">
                  <div className="flex items-center justify-between gap-2 border-b border-border/30 pb-2">
                    <span className="flex items-center gap-2 text-xs font-semibold text-foreground">
                      <FileText className="h-3.5 w-3.5 text-cyan-400" />
                      {n.title}
                    </span>
                    <span className="font-mono text-[10px] text-muted-foreground">{n.note_type}</span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-foreground/85">{n.content}</p>
                </article>
              ))}
            </div>
          </div>
        )}

        {/* Evidence Chunks */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              {hasSearched ? `Evidence Citations (${items.length})` : `Sample Preview (${items.length})`}
            </h2>
            {!hasSearched && (
              <span className="text-xs font-mono text-muted-foreground">Run a query above for live results</span>
            )}
          </div>

          {items.length === 0 ? (
            <div className="rounded-xl border border-border/50 bg-background-surface/30 p-6 text-center text-xs text-muted-foreground">
              No book chunks matched yet. Upload books or teach your Brain new facts above.
            </div>
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <article
                  key={item.chunk_id}
                  className="rounded-xl border border-border/50 bg-background-surface/40 p-5 transition-all hover:border-cyan-500/40 hover:bg-cyan-500/[0.02]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/30 pb-3">
                    <div className="flex items-center gap-2">
                      <BookOpen className="h-4 w-4 text-cyan-400" />
                      <span className="text-xs font-semibold text-foreground">{item.book_title}</span>
                      <span className="text-muted-foreground">·</span>
                      <span className="text-xs text-muted-foreground">{item.chapter_title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-mono font-medium text-cyan-400">
                        Score {(item.score * 100).toFixed(1)}%
                      </span>
                      <span className="font-mono text-[10px] text-muted-foreground">
                        Chunk #{item.sequence}
                      </span>
                    </div>
                  </div>
                  <p className="mt-3 text-xs leading-relaxed text-foreground/90 font-sans">
                    {item.content}
                  </p>
                </article>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
