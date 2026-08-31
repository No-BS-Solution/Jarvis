/**
 * Shared helpers for the "what JARVIS is doing" activity trace.
 *
 * `humanizeTool` turns a raw tool name + input into a short, present-tense
 * status line (Claude-style: "Searching the web…", "Controlling Teams…").
 * `LEAVES_JARVIS` is the set of tools that take JARVIS out to the real
 * desktop/browser — when one runs we step the window aside so you can watch
 * the real app, then pop back when it finishes or gets stuck.
 */

// Tools that make JARVIS act on the real screen (browser / other apps).
export const LEAVES_JARVIS = new Set([
  'open_application', 'browser_agent', 'smart_browser_execute',
  'get_screen_state', 'take_screenshot', 'click', 'type_text',
  'hotkey', 'scroll', 'control_app', 'ui_click', 'ui_type',
  // UI-automation entry points also mean JARVIS is driving another app — step
  // aside on these too, so its own window is gone before it starts (the routine
  // leads with ui_focus/ui_inspect, not a screenshot).
  'ui_focus', 'ui_inspect',
]);

const firstStr = (input, ...keys) => {
  if (!input || typeof input !== 'object') return '';
  for (const k of keys) {
    const v = input[k];
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  return '';
};

const clip = (s, n = 60) => (s.length > n ? s.slice(0, n - 1) + '…' : s);

// Raw tool → { verb, icon } used for the friendly label.
const LABELS = {
  web_search: { verb: 'Searching the web', icon: '🔎' },
  read_emails: { verb: 'Reading your email', icon: '✉️' },
  read_meetings: { verb: 'Checking your calendar', icon: '📅' },
  send_email: { verb: 'Composing an email', icon: '✉️' },
  create_note: { verb: 'Writing a note', icon: '📝' },
  browser_agent: { verb: 'Browsing the web', icon: '🌐' },
  smart_browser_execute: { verb: 'Working in the browser', icon: '🌐' },
  open_application: { verb: 'Opening an app', icon: '🪟' },
  control_app: { verb: 'Controlling an app', icon: '🖱️' },
  get_screen_state: { verb: 'Looking at the screen', icon: '👁️' },
  take_screenshot: { verb: 'Looking at the screen', icon: '👁️' },
  click: { verb: 'Clicking', icon: '🖱️' },
  ui_click: { verb: 'Clicking', icon: '🖱️' },
  type_text: { verb: 'Typing', icon: '⌨️' },
  ui_type: { verb: 'Typing', icon: '⌨️' },
  hotkey: { verb: 'Pressing keys', icon: '⌨️' },
  scroll: { verb: 'Scrolling', icon: '🖱️' },
  run_command: { verb: 'Running a command', icon: '⌘' },
  read_file: { verb: 'Reading a file', icon: '📄' },
  write_file: { verb: 'Writing a file', icon: '📄' },
};

/**
 * Human-friendly, present-tense status for a tool call.
 * Returns { icon, label } — label already includes a short object where useful.
 */
export function humanizeTool(tool, input) {
  const base = LABELS[tool];
  const icon = base?.icon || '⚡';
  let label = base?.verb || titleize(tool);

  switch (tool) {
    case 'web_search': {
      const q = firstStr(input, 'query', 'q');
      if (q) label = `Searching the web for “${clip(q, 40)}”`;
      break;
    }
    case 'open_application':
    case 'control_app': {
      const app = firstStr(input, 'app', 'name', 'application', 'target');
      if (app) label = `${base.verb.replace(/ (an?|the) .*/, '')} ${app}`;
      break;
    }
    case 'type_text':
    case 'ui_type': {
      const t = firstStr(input, 'text', 'value');
      if (t) label = `Typing “${clip(t, 40)}”`;
      break;
    }
    case 'browser_agent':
    case 'smart_browser_execute': {
      const task = firstStr(input, 'task', 'goal', 'url', 'instruction');
      if (task) label = `Browsing: ${clip(task, 48)}`;
      break;
    }
    case 'create_note': {
      const title = firstStr(input, 'title');
      if (title) label = `Writing note: ${clip(title, 40)}`;
      break;
    }
    case 'run_command': {
      const cmd = firstStr(input, 'command', 'cmd');
      if (cmd) label = `Running: ${clip(cmd, 44)}`;
      break;
    }
    default:
      break;
  }
  return { icon, label };
}

function titleize(tool) {
  return String(tool || 'Working')
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/** True if any tool in the list takes JARVIS out to the real screen. */
export function anyLeavesJarvis(tools = []) {
  return tools.some((t) => LEAVES_JARVIS.has(t.tool));
}
