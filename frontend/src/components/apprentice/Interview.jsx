import React, { useState } from 'react';
import Button from '../shared/Button';
import { Robot } from '../shared/Icons';

/**
 * First-run onboarding interview. The apprentice asks focused questions one at a
 * time to learn how you work. Answers are saved to your profile and feed the
 * apprentice's system prompt.
 */
export default function Interview({ questions, onComplete }) {
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [value, setValue] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const q = questions[idx];
  const isLast = idx === questions.length - 1;
  const progress = Math.round(((idx) / questions.length) * 100);

  const advance = async () => {
    const nextAnswers = { ...answers, [q.id]: value.trim() };
    setAnswers(nextAnswers);
    setValue('');
    if (isLast) {
      setSubmitting(true);
      await onComplete(nextAnswers);
      setSubmitting(false);
    } else {
      setIdx((i) => i + 1);
    }
  };

  const skip = () => (isLast ? advance() : setIdx((i) => i + 1));

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) advance();
  };

  if (!q) return null;

  return (
    <div style={{
      height: '100vh', display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center', background: 'var(--bg-base)', padding: 24,
    }}>
      <div style={{ width: 620, maxWidth: '92%' }}>
        {/* header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 24 }}>
          <span style={{
            width: 44, height: 44, borderRadius: 'var(--radius-md)',
            background: 'var(--accent-dim)', color: 'var(--accent)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <Robot size={24} />
          </span>
          <div>
            <div style={{ fontSize: 18, fontWeight: 600 }}>Let's get me up to speed</div>
            <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
              A few questions so I can start working the way you do.
            </div>
          </div>
        </div>

        {/* progress */}
        <div style={{ height: 3, borderRadius: 2, background: 'var(--border-default)', marginBottom: 24 }}>
          <div style={{
            width: `${progress}%`, height: '100%', background: 'var(--accent)',
            borderRadius: 2, transition: 'width var(--duration-ui) var(--ease-ui)',
          }} />
        </div>

        {/* question */}
        <div style={{ fontSize: 12, color: 'var(--text-dim)', marginBottom: 8 }}>
          Question {idx + 1} of {questions.length}
        </div>
        <div style={{ fontSize: 20, fontWeight: 600, marginBottom: 16 }}>{q.q}</div>

        <textarea
          autoFocus
          value={value}
          rows={4}
          placeholder="Type your answer… (Cmd/Ctrl+Enter to continue)"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
          style={{
            width: '100%', resize: 'vertical', padding: '12px 14px', marginBottom: 20,
            background: 'var(--bg-surface)', border: '1px solid var(--border-default)',
            borderRadius: 'var(--radius-md)', color: 'var(--text-primary)',
            fontSize: 14, lineHeight: 1.5, outline: 'none',
          }}
        />

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <Button variant="ghost" onClick={skip} disabled={submitting}>Skip</Button>
          <Button variant="primary" size="lg" onClick={advance} disabled={submitting}>
            {submitting ? 'Saving…' : isLast ? 'Finish & meet my apprentice' : 'Next'}
          </Button>
        </div>
      </div>
    </div>
  );
}
