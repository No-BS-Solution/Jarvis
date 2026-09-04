import { useEffect, useRef, useState } from 'react';

/**
 * Lightweight listener for the floating widget: surfaces meeting-related events
 * (5-min heads-up reminders and the at-start "record this?" prompt) so they show
 * IN THE FLOATING BAR instead of popping the big JARVIS window.
 *
 * The backend broadcasts these to every connected socket, so we just open a thin
 * read-only connection and pick out the two event types we care about.
 */
export function useMeetingAlerts(url = 'ws://localhost:8000/ws') {
  const [reminder, setReminder] = useState('');       // transient heads-up text
  const [meeting, setMeeting] = useState(null);        // { title } → show Record card
  const wsRef = useRef(null);
  const reconnect = useRef(null);
  const clearTimer = useRef(null);
  const meetingTimer = useRef(null);

  useEffect(() => {
    let closed = false;

    const connect = () => {
      let ws;
      try { ws = new WebSocket(url); } catch { return; }
      wsRef.current = ws;
      ws.onmessage = (evt) => {
        let msg;
        try { msg = JSON.parse(evt.data); } catch { return; }
        const data = msg.data || {};
        if (msg.type === 'reminder') {
          setReminder(data.text || 'Reminder');
          clearTimeout(clearTimer.current);
          clearTimer.current = setTimeout(() => setReminder(''), 15000);
        } else if (msg.type === 'meeting_record_prompt') {
          setMeeting({ title: data.title || 'Meeting' });
          // Auto-dismiss after 10 min so a stale card can't linger into the next
          // meeting's heads-up (which is what made it look like it fired early).
          clearTimeout(meetingTimer.current);
          meetingTimer.current = setTimeout(() => setMeeting(null), 600000);
        }
      };
      ws.onclose = () => { if (!closed) reconnect.current = setTimeout(connect, 3000); };
      ws.onerror = () => { try { ws.close(); } catch { /* noop */ } };
    };
    connect();

    return () => {
      closed = true;
      clearTimeout(reconnect.current);
      clearTimeout(clearTimer.current);
      clearTimeout(meetingTimer.current);
      try { wsRef.current?.close(); } catch { /* noop */ }
    };
  }, [url]);

  return {
    reminder,
    meeting,
    clearReminder: () => setReminder(''),
    clearMeeting: () => setMeeting(null),
  };
}
