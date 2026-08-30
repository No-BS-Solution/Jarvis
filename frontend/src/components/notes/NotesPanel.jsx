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
 * You can also write your own note: "＋ New note" opens a simple title + Markdown
 * editor; the same editor lets you edit an existing note ("Edit").
 */
export default function NotesPanel() {
  const open = useAppStore((s) => s.notesOpen);
  const setOpen = useAppStore((s) => s.setNotesOpen);
  const setToast = useAppStore((s) => s.setToast);
  const [notes, setNotes] = useState([]);
  const [dir, setDir] = useState('');
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(false);
  // Editor state: null = not editing; otherwise { title, content, original }
  const [editor, setEditor] = useState(null);
  const [saving, setSaving] = useState(false);

  const load = () => {
    setLoading(true);
    return api.listNotes()
      .then((res) => { setNotes(res.notes || []); setDir(res.dir || ''); return res.notes || []; })
      .catch(() => { setNotes([]); return []; })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!open) return;
    setEditor(null);
    load().then((list) => setSelected(list[0] || null));
  }, [open]);

  const remove = async (name) => {
    await api.deleteNote(name);
    const next = notes.filter((n) => n.name !== name);
    setNotes(next);
    if (selected?.name === name) setSelected(next[0] || null);
  };

  const startNew = () => setEditor({ title: '', content: '', original: null });
  const startEdit = () => selected && setEditor({ title: selected.name, content: selected.content, original: selected.name });

  const saveEditor = async () => {
    const title = editor.title.trim();
    if (!title) { setToast({ text: 'Give the note a title', tone: 'error' }); return; }
    setSaving(true);
    try {
      // Renaming an existing note: write the new title, then drop the old file.
      await api.createNote(title, editor.content);
      if (editor.original && editor.original !== title) {
        try { await api.deleteNote(editor.original); } catch { /* noop */ }
      }
      const list = await load();
      setSelected(list.find((n) => n.name === title) || list[0] || null);
      setEditor(null);
      setToast({ text: 'Note saved ✓', tone: 'ok' });
    } catch (e) {
      setToast({ text: 'Could not save note', tone: 'error' });
    } finally { setSaving(false); }
  };

  return (
    <SlideOver open={open} onClose={() => setOpen(false)} title="Notes & Action Plans"
      icon={<span style={{ color: 'var(--os-accent)', display: 'flex' }}><Doc size={20} /></span>}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
        <div style={{ fontSize: 11, color: 'var(--ink-3)', fontFamily: 'var(--font-mono)', flex: 1,
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{dir}</div>
        <Button size="sm" onClick={startNew}>＋ New note</Button>
      </div>

      {editor ? (
        <NoteEditor
          editor={editor} setEditor={setEditor} onSave={saveEditor}
          onCancel={() => setEditor(null)} saving={saving}
        />
      ) : (
        <div style={{ display: 'flex', gap: 18, height: 'calc(100vh - 200px)' }}>
          {/* list */}
          <div style={{ width: 300, flexShrink: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 5 }}>
            {loading && <div style={{ color: 'var(--ink-3)', fontSize: 12 }}>Loading…</div>}
            {!loading && notes.length === 0 && (
              <div style={{ color: 'var(--ink-3)', fontSize: 12, lineHeight: 1.6 }}>
                No notes yet. Write one with “＋ New note”, or capture a meeting — its summary shows up here.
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
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                  <span style={{ fontSize: 16, fontWeight: 700, color: 'var(--ink)', flex: 1 }}>{selected.name}</span>
                  <Button size="sm" onClick={startEdit}>Edit</Button>
                  <Button variant="danger" size="sm" onClick={() => remove(selected.name)}>Delete</Button>
                </div>
                <div className="md-body" style={{ fontSize: 13.5, color: 'var(--ink)', lineHeight: 1.6 }}>
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{stripFrontmatter(selected.content)}</ReactMarkdown>
                </div>
              </>
            ) : (
              <div style={{ color: 'var(--ink-3)', fontSize: 12 }}>Select a note to read it, or write a new one.</div>
            )}
          </div>
        </div>
      )}
    </SlideOver>
  );
}

function NoteEditor({ editor, setEditor, onSave, onCancel, saving }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: 'calc(100vh - 200px)' }}>
      <input
        autoFocus
        value={editor.title}
        placeholder="Note title"
        onChange={(e) => setEditor((ed) => ({ ...ed, title: e.target.value }))}
        style={{
          height: 44, padding: '0 14px', borderRadius: 12, fontSize: 16, fontWeight: 600,
          border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
          color: 'var(--ink)', outline: 'none',
        }}
      />
      <textarea
        value={editor.content}
        placeholder="Write your note in Markdown…"
        onChange={(e) => setEditor((ed) => ({ ...ed, content: e.target.value }))}
        style={{
          flex: 1, resize: 'none', padding: '14px', borderRadius: 12, fontSize: 14, lineHeight: 1.6,
          border: '1px solid var(--glass-border)', background: 'rgba(255,255,255,0.9)',
          color: 'var(--ink)', outline: 'none', fontFamily: 'var(--font-mono)',
        }}
      />
      <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button onClick={onSave} disabled={saving}>{saving ? 'Saving…' : 'Save note'}</Button>
      </div>
    </div>
  );
}
