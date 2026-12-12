import { useEffect, useRef, useState } from 'react';
import { Activity, Bot, BrainCircuit, FileText, Image, Mic, Search, Settings, Smartphone, Sparkles, Wifi, Send, PanelLeft, Plus } from 'lucide-react';

const API = import.meta.env.VITE_KORA_API_URL ?? 'http://127.0.0.1:8000';
const WELCOME: Message = {
  role: 'assistant',
  content: 'Hi, I’m KORA. Ask me anything to start a conversation with your local AI model.',
  provider: 'KORA Assistant'
};

type Message = { role: 'user' | 'assistant'; content: string; provider?: string };
type ProviderInfo = { available: boolean; model: string; detail: string };

export default function App() {
  const [online, setOnline] = useState(false);
  const [providerInfo, setProviderInfo] = useState<ProviderInfo | null>(null);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([WELCOME]);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const response = await fetch(`${API}/api/v1/health`);
        if (active) setOnline(response.ok);
      } catch {
        if (active) setOnline(false);
      }

      try {
        const response = await fetch(`${API}/api/v1/providers`);
        if (!response.ok) throw new Error(`Provider status returned ${response.status}`);
        const data = await response.json();
        if (active) setProviderInfo(data.providers?.[0] ?? null);
      } catch {
        if (active) setProviderInfo(null);
      }
    };
    void check();
    const timer = window.setInterval(check, 10000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    const savedId = window.localStorage.getItem('kora.conversationId');
    const id = savedId ? Number(savedId) : null;
    if (!id || !Number.isInteger(id) || id < 1) return;

    setConversationId(id);
    fetch(`${API}/api/v1/conversations/${id}/messages`)
      .then(async response => {
        if (response.status === 404) {
          window.localStorage.removeItem('kora.conversationId');
          setConversationId(null);
          return null;
        }
        if (!response.ok) throw new Error(`Conversation history returned ${response.status}`);
        return response.json();
      })
      .then(history => {
        if (!Array.isArray(history)) return;
        setMessages([
          WELCOME,
          ...history.map((item: { role: 'user' | 'assistant'; content: string; provider?: string }) => ({
            role: item.role,
            content: item.content,
            provider: item.role === 'assistant' ? item.provider : undefined
          }))
        ]);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, busy]);

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setMessages(prev => [...prev, { role: 'user', content: text }]);
    setInput('');
    setBusy(true);
    try {
      const response = await fetch(`${API}/api/v1/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, conversation_id: conversationId })
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(typeof data.detail === 'string' ? data.detail : `Backend returned ${response.status}`);
      }
      const data = await response.json();
      setConversationId(data.conversation_id);
      window.localStorage.setItem('kora.conversationId', String(data.conversation_id));
      setMessages(prev => [...prev, { role: 'assistant', content: data.response, provider: data.provider }]);
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Unexpected chat error.';
      setMessages(prev => [...prev, { role: 'assistant', content: message, provider: 'Chat error' }]);
    } finally {
      setBusy(false);
    }
  }

  function startNewChat() {
    setConversationId(null);
    setMessages([WELCOME]);
    window.localStorage.removeItem('kora.conversationId');
  }

  const nav = [
    { label: 'Overview', icon: Activity }, { label: 'KORA Brain', icon: BrainCircuit },
    { label: 'Research', icon: Search }, { label: 'Analytics', icon: Activity },
    { label: 'Documents', icon: FileText }, { label: 'Creative Studio', icon: Image },
    { label: 'Voice Assistant', icon: Mic }, { label: 'Connected Devices', icon: Smartphone },
    { label: 'AI Agents', icon: Bot }, { label: 'Settings', icon: Settings }
  ];

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Sparkles size={21}/></div><div><b>KORA</b><small>AI WORKSPACE</small></div></div>
      <div className="nav-label">WORKSPACE</div>
      {nav.map(({label, icon: Icon}, i) => <button key={label} className={`nav-item ${i === 1 ? 'selected' : ''}`}><Icon size={17}/><span>{label}</span></button>)}
      <div className="sidebar-bottom"><div className="profile"><div className="avatar">K</div><div><b>Personal Workspace</b><small>Local development</small></div></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb"><PanelLeft size={17}/><span>Workspace / <b>KORA Brain</b></span></div><div className="status"><span className={`dot ${online ? 'on' : ''}`}></span>{online ? 'Backend connected' : 'Backend offline'}<span className="mode">{providerInfo?.available ? providerInfo.model : 'LOCAL AI OFFLINE'}</span></div></header>
      <section className="content">
        <div className="heading"><div><div className="eyebrow">YOUR PERSONAL AI ECOSYSTEM</div><h1>Think beyond limits.</h1><p>One workspace for intelligence, creativity and connection.</p></div><div className="brain-icon"><BrainCircuit size={30}/></div></div>
        <div className="cards">
          <div className="info-card"><span>AI MODE</span><b><Wifi size={16}/> Hybrid-ready</b><small>Cloud + Local provider architecture</small></div>
          <div className="info-card"><span>BACKEND</span><b><span className={`dot ${online ? 'on' : ''}`}></span>{online ? 'Connected' : 'Not connected'}</b><small>FastAPI service status</small></div>
          <div className="info-card"><span>WORKSPACE</span><b><Sparkles size={16}/> Personal</b><small>Private development environment</small></div>
        </div>
        <div className="chat-panel">
          <div className="chat-head"><div className="chat-title"><div className="assistant-icon"><Sparkles size={18}/></div><div><b>KORA Assistant</b><small>{providerInfo?.available ? `Local model · ${providerInfo.model}` : 'Local model unavailable · start Ollama to chat'}</small></div></div><button className="new-chat" onClick={startNewChat} title="Start a new conversation"><Plus size={15}/> New chat</button></div>
          <div className="messages">{messages.map((m, i) => <div key={i} className={`message ${m.role}`}><div className="bubble">{m.content}{m.provider && <small className="provider">{m.provider}</small>}</div></div>)}{busy && <div className="message assistant"><div className="bubble muted">KORA is thinking…</div></div>}<div ref={messagesEndRef}/></div>
          <form className="composer" onSubmit={sendMessage}><input value={input} onChange={e => setInput(e.target.value)} placeholder="Message KORA..." /><button disabled={busy || !input.trim()} aria-label="Send message"><Send size={17}/></button></form>
          <div className="disclaimer">{providerInfo?.available ? 'Your messages are processed by the configured local model.' : providerInfo?.detail ?? 'Start Ollama and install the configured model to enable chat.'}</div>
        </div>
        <footer> KORA AI <span>Think. Create. Connect.</span></footer>
      </section>
    </main>
  </div>;
}
