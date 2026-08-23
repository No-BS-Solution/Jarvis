import React, { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import SlideOver from '../os/SlideOver';
import Button from '../shared/Button';
import { Doc } from '../shared/Icons';

/** Strip a leading `---\n...\n---` YAML frontmatter block for clean rendering. */
function stripFrontmatter(text) {
  if (!text) return '';
  const m = text.match(/^---\n[\s\S]*?\n---\n?/);
  return m ? text.slice(m[0].length) : text;
}
import { relativeTime } from '../../utils';
import { api } from '../../api';
import { useAppStore } from '../../store/appStore';

/**
 * Notes & Action Plans — saved Markdown output. Slides in full-width from the left.
 */
export default function NotesPanel() {
  const open = useAppStore((s) => s.notesOpen);
  const setOpen = useAppStore((s) => s.setNotesOpen);
  const [notes, setNotes] = useState([]);
  const [dir, setDir] = useState('');
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    api.listNotes()
      .then((res) => { setNotes(res.notes || []); setDir(res.dir || ''); setSelected((res.notes || [])[0] || null); })
      .catch(() => setNotes([]))
      .finally(() => setLoading(false));
  }, [open]);

  const remove = async (name) => {
    await api.deleteNote(name);
    const next = notes.filter((n) => n.name !== name);
    setNotes(next);
    if (selected?.name === name) setSelected(next[0] || null);
  };

  return (
    <SlideOver open={open} onClose={() => setOpen(false)} title="Notes & Action Plans"
      icon={<span style={{ color: 'var(--os-accent)', display: 'flex' }}><Doc size={20} /></span>}>
      <div style={{ fontSize: 11, color: 'var(--ink-3)', marginBottom: 14, fontFamily: 'var(--font-mono)' }}>{dir}</div>
      <div style={{ display: 'flex', gap: 18, height: 'calc(100vh - 170px)' }}>
        {/* list */}
        <div style={{ width: 300, flexShrink: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 5 }}>
          {loading && <div style={{ color: 'var(--ink-3)', fontSize: 12 }}>Loading…</div>}
          {!loading && notes.length === 0 && (
            <div style={{ color: 'var(--ink-3)', fontSize: 12, lineHeight: 1.6 }}>
              No notes yet. When a skill saves output (meeting notes, summaries), it appears here.
            </div>
          )}
          {notes.map((n) => (
            <button key={n.name} onClick={() => setSelected(n)} className="glass-hoverable" style={{
              textAlign: 'left', padding: '10px 12px', borderRadius: 12, cursor: 'pointer', border: '1px solid var(--glass-border)',
              background: selected?.name === n.name ? 'var(--os-accent-soft)' : 'var(--glass-strong)',
            }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: selected?.name === n.name ? 'var(--os-accent)' : 'var(--ink)',
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{n.name}</div>
              <div style={{ fontSize: 10, color: 'var(--ink-3)' }}>{relativeTime(n.modified)}</div>
            </button>
          ))}
        </div>
        {/* content */}
        <div style={{ flex: 1, overflowY: 'auto', background: 'rgba(255,255,255,0.75)',
          border: '1px solid var(--glass-border)', borderRadius: 14, padding: 20 }}>
          {selected ? (
            <>
              <div style={{ display: 'flex', alignItems: 'center', marginBottom: 12 }}>
                <span style={{ fontSize: 16, fontWeight: 700, color: 'var(--ink)', flex: 1 }}>{selected.name}</span>
                <Button variant="danger" size="sm" onClick={() => remove(selected.name)}>Delete</Button>
              </div>
              <div className="md-body" style={{ fontSize: 13.5, color: 'var(--ink)', lineHeight: 1.6 }}>
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{stripFrontmatter(selected.content)}</ReactMarkdown>
              </div>
            </>
          ) : (
            <div style={{ color: 'var(--ink-3)', fontSize: 12 }}>Select a note to read it.</div>
          )}
        </div>
      </div>
    </SlideOver>
  );
}
