import { useEffect, useId, useRef, useState } from 'react';
import {
  Activity, Bot, FileText, Image, Mic, Search, Smartphone, Sparkles,
  Download, ExternalLink, LoaderCircle, Play, Save, Volume2, Workflow, Laptop
} from 'lucide-react';
import mermaid from 'mermaid';
import { apiHeaders, apiUrl, getApiBaseUrl, getApiToken, saveApiSettings } from './api';

const RESEARCH_STORAGE_KEY = 'kora.research-notebook';

export type WorkspacePage =
  | 'Overview'
  | 'KORA Brain'
  | 'Research'
  | 'Analytics'
  | 'Documents'
  | 'Creative Studio'
  | 'Flowcharts'
  | 'Voice Assistant'
  | 'Connected Devices'
  | 'AI Agents'
  | 'Settings';

type Props = {
  page: WorkspacePage;
  online: boolean;
  providerName: string;
  providerModel: string;
  providerType: string;
  onNavigate: (page: WorkspacePage) => void;
};

function downloadFile(filename: string, content: BlobPart, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Overview({ online, providerName, providerModel, providerType, onNavigate }: Props) {
  const actions: WorkspacePage[] = ['KORA Brain', 'Research', 'Analytics', 'Documents'];
  return <section className="tool-panel">
    <div className="tool-heading"><Activity size={20}/><div><h2>Workspace overview</h2><p>Your working tools and connection status.</p></div></div>
    <div className="tool-grid">
      <div className="tool-card"><span>BACKEND</span><strong className={online ? 'success-text' : 'error-text'}>{online ? 'Connected' : 'Offline'}</strong><small>Local KORA API</small></div>
      <div className="tool-card"><span>AI PROVIDER</span><strong>{providerName || 'Checking…'}</strong><small>{providerType} · {providerModel}</small></div>
      <div className="tool-card"><span>PRIVACY</span><strong>Local-first chat</strong><small>Provider keys stay on the backend.</small></div>
    </div>
    <h3 className="tool-section-title">Open a workspace</h3>
    <div className="quick-actions">{actions.map(page => <button key={page} className="secondary-button" onClick={() => onNavigate(page)}>{page}<ExternalLink size={14}/></button>)}</div>
  </section>;
}

type SavedResearch = { query: string; sources: string; notes: string };

function ResearchTool() {
  const saved = (() => {
    try {
      return JSON.parse(window.localStorage.getItem(RESEARCH_STORAGE_KEY) ?? '{}') as Partial<SavedResearch>;
    } catch {
      return {};
    }
  })();
  const [query, setQuery] = useState(saved.query ?? '');
  const [sources, setSources] = useState(saved.sources ?? '');
  const [notes, setNotes] = useState(saved.notes ?? '');
  const [summary, setSummary] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  function saveResearch() {
    window.localStorage.setItem(RESEARCH_STORAGE_KEY, JSON.stringify({ query, sources, notes }));
    setError('');
  }

  async function summarize(e: React.FormEvent) {
    e.preventDefault();
    if (!notes.trim() || busy) return;
    setBusy(true);
    setError('');
    setSummary('');
    try {
      const response = await fetch(apiUrl('/api/v1/chat'), {
        method: 'POST',
        headers: apiHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          message: `Summarize these user-provided research notes only. Do not invent facts or citations. Clearly say if the notes do not support a conclusion.\n\nResearch question: ${query || 'Not specified'}\n\nSources:\n${sources}\n\nNotes:\n${notes}`
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not summarize the notes.');
      setSummary(data.response);
      saveResearch();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Research summary failed.');
    } finally {
      setBusy(false);
    }
  }

  function openSearch() {
    if (!query.trim()) return;
    const url = `https://www.google.com/search?q=${encodeURIComponent(query.trim())}`;
    window.open(url, '_blank', 'noopener,noreferrer');
  }

  function exportResearch() {
    const sourceList = sources.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    const document = [
      `# ${query || 'Research notes'}`, '',
      '## Summary', summary || 'No AI summary generated yet.', '',
      '## Notes', notes || 'No notes added.', '',
      '## Sources', ...(sourceList.length ? sourceList.map((source, index) => `${index + 1}. ${source}`) : ['No sources added.'])
    ].join('\n');
    downloadFile('kora-research-notes.md', document, 'text/markdown;charset=utf-8');
  }

  return <section className="tool-panel">
    <div className="tool-heading"><Search size={20}/><div><h2>Research notebook</h2><p>Search the web, keep your own sources, and summarize only the notes you provide.</p></div></div>
    <form className="tool-form" onSubmit={summarize}>
      <label>Research question<input value={query} onChange={event => setQuery(event.target.value)} placeholder="What are you researching?" maxLength={500}/></label>
      <div className="quick-actions">
        <button type="button" className="secondary-button" onClick={openSearch} disabled={!query.trim()}>Search web <ExternalLink size={14}/></button>
        <button type="button" className="secondary-button" onClick={saveResearch}><Save size={14}/> Save notebook</button>
      </div>
      <label>Source URLs (one per line)<textarea value={sources} onChange={event => setSources(event.target.value)} rows={3} placeholder="Paste links you reviewed. KORA will not claim to have opened them."/></label>
      <label>Your research notes<textarea value={notes} onChange={event => setNotes(event.target.value)} rows={7} placeholder="Paste excerpts or write notes from your sources. KORA summarizes only this text."/></label>
      <div className="quick-actions"><button className="primary-button" disabled={!notes.trim() || busy}><Sparkles size={15}/>{busy ? 'Summarizing…' : 'Summarize notes'}</button><button type="button" className="secondary-button" onClick={exportResearch}><Download size={14}/> Export notes</button></div>
    </form>
    {error && <p className="tool-error" role="alert">{error}</p>}
    {summary && <article className="tool-result"><h3>AI summary</h3><p className="prewrap">{summary}</p>{sources.split(/\r?\n/).map(source => source.trim()).filter(source => /^https?:\/\//i.test(source)).map(source => <p key={source}><a href={source} target="_blank" rel="noreferrer">{source}</a></p>)}</article>}
  </section>;
}

type TableData = { headers: string[]; rows: string[][] };

function parseCsv(text: string): TableData {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char === '"' && text[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        cell += char;
      }
    } else if (char === '"' && cell.length === 0) {
      quoted = true;
    } else if (char === ',') {
      row.push(cell);
      cell = '';
    } else if (char === '\n' || char === '\r') {
      if (char === '\r' && text[index + 1] === '\n') index += 1;
      row.push(cell);
      if (row.some(value => value.trim())) rows.push(row);
      row = [];
      cell = '';
    } else {
      cell += char;
    }
  }
  if (quoted) throw new Error('The CSV has an unclosed quoted field.');
  row.push(cell);
  if (row.some(value => value.trim())) rows.push(row);
  if (rows.length < 2) throw new Error('Choose a CSV with a header and at least one data row.');
  const width = rows[0].length;
  if (rows.slice(1).some(dataRow => dataRow.length !== width)) {
    throw new Error('The CSV rows have different numbers of columns. Check the file format.');
  }
  return { headers: rows[0], rows: rows.slice(1) };
}

function AnalyticsTool() {
  const [table, setTable] = useState<TableData | null>(null);
  const [filename, setFilename] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadFile(file?: File) {
    if (!file) return;
    setError('');
    setTable(null);
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setError('Upload a CSV file. Other formats are not processed.');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setError('CSV files must be 2 MB or smaller.');
      return;
    }
    setBusy(true);
    try {
      const contents = await file.text();
      const data = parseCsv(contents);
      if (data.rows.length > 20000) throw new Error('This preview supports up to 20,000 data rows.');
      setTable(data);
      setFilename(file.name);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not read the CSV.');
    } finally {
      setBusy(false);
    }
  }

  const summary = table?.headers.map((header, index) => {
    const values = table.rows.map(row => row[index]?.trim() ?? '');
    const numbers = values.filter(Boolean).map(Number);
    const numeric = numbers.length > 0 && numbers.every(Number.isFinite);
    return {
      header,
      filled: values.filter(Boolean).length,
      numeric,
      total: numeric ? numbers.reduce((sum, value) => sum + value, 0) : 0,
      average: numeric ? numbers.reduce((sum, value) => sum + value, 0) / numbers.length : 0
    };
  });

  function exportSummary() {
    if (!summary) return;
    const escapeCell = (value: string | number) => {
      const text = String(value);
      const safe = /^[\s]*[=+\-@]/.test(text) ? `'${text}` : text;
      return `"${safe.replace(/"/g, '""')}"`;
    };
    const rows = [
      ['Column', 'Filled rows', 'Numeric', 'Sum', 'Average'],
      ...summary.map(column => [column.header, column.filled, column.numeric ? 'yes' : 'no', column.total.toFixed(4), column.average.toFixed(4)])
    ];
    downloadFile('kora-analytics-summary.csv', rows.map(row => row.map(escapeCell).join(',')).join('\r\n'), 'text/csv;charset=utf-8');
  }

  return <section className="tool-panel">
    <div className="tool-heading"><Activity size={20}/><div><h2>CSV analytics</h2><p>Files are parsed in this browser; no data is uploaded to KORA.</p></div></div>
    <label className="file-picker">Choose a CSV<input type="file" accept=".csv,text/csv" onChange={event => void loadFile(event.target.files?.[0])}/></label>
    {busy && <p className="muted">Reading file…</p>}
    {error && <p className="tool-error" role="alert">{error}</p>}
    {table && summary && <>
      <div className="table-meta"><strong>{filename}</strong><span>{table.rows.length.toLocaleString()} rows · {table.headers.length} columns</span><button className="secondary-button" onClick={exportSummary}><Download size={14}/> Export summary</button></div>
      <div className="table-scroll"><table><thead><tr>{table.headers.map((header, index) => <th key={`${header}-${index}`}>{header}</th>)}</tr></thead><tbody>{table.rows.slice(0, 10).map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, index) => <td key={index}>{cell}</td>)}</tr>)}</tbody></table></div>
      {table.rows.length > 10 && <p className="muted">Showing the first 10 rows of {table.rows.length.toLocaleString()}.</p>}
      <h3 className="tool-section-title">Column summary</h3>
      <div className="table-scroll"><table><thead><tr><th>Column</th><th>Filled</th><th>Type</th><th>Sum</th><th>Average</th></tr></thead><tbody>{summary.map((column, index) => <tr key={`${column.header}-${index}`}><td>{column.header}</td><td>{column.filled}</td><td>{column.numeric ? 'Number' : 'Text'}</td><td>{column.numeric ? column.total.toLocaleString(undefined, { maximumFractionDigits: 3 }) : '—'}</td><td>{column.numeric ? column.average.toLocaleString(undefined, { maximumFractionDigits: 3 }) : '—'}</td></tr>)}</tbody></table></div>
    </>}
  </section>;
}

function DocumentsTool() {
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const templates = {
    blank: '',
    notes: '# Meeting notes\n\n## Attendees\n\n## Discussion\n\n## Decisions\n\n## Action items\n',
    report: '# Report\n\n## Executive summary\n\n## Findings\n\n## Recommendations\n',
    letter: '# Letter\n\nDate: \n\nDear \n\n\n\nSincerely,\n'
  };
  function useTemplate(value: string) {
    const template = templates[value as keyof typeof templates];
    setBody(template);
    if (!title && value !== 'blank') setTitle(value === 'notes' ? 'Meeting notes' : value === 'report' ? 'Report' : 'Letter');
  }
  return <section className="tool-panel">
    <div className="tool-heading"><FileText size={20}/><div><h2>Document studio</h2><p>Draft, edit, and export Markdown or plain-text documents on this device.</p></div></div>
    <div className="quick-actions">
      <button className="secondary-button" onClick={() => useTemplate('blank')}>Blank</button>
      <button className="secondary-button" onClick={() => useTemplate('notes')}>Meeting notes template</button>
      <button className="secondary-button" onClick={() => useTemplate('report')}>Report template</button>
      <button className="secondary-button" onClick={() => useTemplate('letter')}>Letter template</button>
    </div>
    <div className="tool-form">
      <label>Document title<input value={title} onChange={event => setTitle(event.target.value)} placeholder="Untitled document" maxLength={120}/></label>
      <label>Content<textarea className="document-editor" value={body} onChange={event => setBody(event.target.value)} placeholder="Start writing here…" rows={16}/></label>
    </div>
    <div className="quick-actions">
      <button className="primary-button" onClick={() => downloadFile(`${(title || 'kora-document').replace(/[<>:"/\\|?*]+/g, '-').trim()}.md`, `# ${title || 'Untitled document'}\n\n${body}`, 'text/markdown;charset=utf-8')}><Download size={14}/> Download Markdown</button>
      <button className="secondary-button" onClick={() => downloadFile(`${(title || 'kora-document').replace(/[<>:"/\\|?*]+/g, '-').trim()}.txt`, body, 'text/plain;charset=utf-8')}><Download size={14}/> Download text</button>
    </div>
  </section>;
}

function CreativeTool() {
  const [prompt, setPrompt] = useState('');
  const [image, setImage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function generate(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim() || busy) return;
    setBusy(true);
    setError('');
    setImage('');
    try {
      const response = await fetch(apiUrl('/api/v1/images/generate'), {
        method: 'POST',
        headers: apiHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ prompt: prompt.trim() })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Image generation failed.');
      setImage(`data:${data.mime_type};base64,${data.image}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Image generation failed.');
    } finally {
      setBusy(false);
    }
  }

  return <section className="tool-panel">
    <div className="tool-heading"><Image size={20}/><div><h2>Creative Studio</h2><p>Cloudflare Workers AI includes 10,000 free Neurons daily. Usage above the free allocation requires a paid plan.</p></div></div>
    <form className="tool-form" onSubmit={generate}>
      <label>Describe the image<textarea value={prompt} onChange={event => setPrompt(event.target.value)} rows={4} maxLength={4000} placeholder="A calm, cinematic landscape at sunrise…"/></label>
      <button className="primary-button" disabled={!prompt.trim() || busy}>{busy ? <LoaderCircle className="spin" size={15}/> : <Sparkles size={15}/>} {busy ? 'Generating…' : 'Generate image'}</button>
    </form>
    {error && <p className="tool-error" role="alert">{error}</p>}
    {image && <div className="generated-image"><img src={image} alt={prompt}/><button className="secondary-button" onClick={() => downloadFile('kora-generated-image.png', Uint8Array.from(atob(image.split(',')[1]), char => char.charCodeAt(0)), 'image/png')}><Download size={14}/> Download image</button></div>}
  </section>;
}

function FlowchartTool() {
  const [description, setDescription] = useState('');
  const [source, setSource] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const previewRef = useRef<HTMLDivElement>(null);
  const generatedId = useId().replace(/[^a-zA-Z0-9_-]/g, '');

  useEffect(() => {
    let active = true;
    const preview = previewRef.current;
    if (!preview || !source.trim()) {
      if (preview) preview.replaceChildren();
      return;
    }
    mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'dark', flowchart: { curve: 'basis' } });
    void mermaid.render(`kora-diagram-${generatedId}`, source).then(({ svg }) => {
      if (active && previewRef.current) {
        previewRef.current.innerHTML = svg;
        setError('');
      }
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : 'The diagram source is not valid Mermaid.');
    });
    return () => { active = false; };
  }, [generatedId, source]);

  async function generate(e: React.FormEvent) {
    e.preventDefault();
    if (!description.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const response = await fetch(apiUrl('/api/v1/diagrams/generate'), {
        method: 'POST',
        headers: apiHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ description: description.trim() })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Flowchart generation failed.');
      setSource(data.mermaid);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Flowchart generation failed.');
    } finally {
      setBusy(false);
    }
  }

  function exportSvg() {
    const svg = previewRef.current?.querySelector('svg');
    if (!svg) return;
    const serialized = new XMLSerializer().serializeToString(svg);
    downloadFile('kora-flowchart.svg', serialized, 'image/svg+xml;charset=utf-8');
  }

  return <section className="tool-panel">
    <div className="tool-heading"><Workflow size={20}/><div><h2>Flowchart studio</h2><p>Describe a process and generate an editable, clean Mermaid diagram with your selected AI provider.</p></div></div>
    <form className="tool-form" onSubmit={generate}>
      <label>What should the flowchart explain?<textarea value={description} onChange={event => setDescription(event.target.value)} rows={4} maxLength={4000} placeholder="Example: Customer submits a request, the team reviews it, then approves or asks for changes."/></label>
      <button className="primary-button" disabled={!description.trim() || busy}>{busy ? <LoaderCircle className="spin" size={15}/> : <Workflow size={15}/>} {busy ? 'Generating…' : 'Generate flowchart'}</button>
      <label>Editable Mermaid source<textarea value={source} onChange={event => setSource(event.target.value)} rows={8} spellCheck={false} placeholder="Generated flowchart source appears here."/></label>
      <button type="button" className="secondary-button" onClick={exportSvg} disabled={!source.trim()}><Download size={14}/> Export neat SVG diagram</button>
    </form>
    {error && <p className="tool-error" role="alert">{error}</p>}
    {source && <div className="diagram-preview" ref={previewRef} role="img" aria-label="Generated flowchart preview"/>}
  </section>;
}

type RecognitionResult = { transcript: string };
type RecognitionEvent = { results: ArrayLike<ArrayLike<RecognitionResult>> };
type RecognitionInstance = {
  lang: string;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => RecognitionInstance;
  webkitSpeechRecognition?: new () => RecognitionInstance;
};

type ApprovedVoiceAction = {
  id: 'show_desktop' | 'open_desktop_folder' | 'open_gmail' | 'youtube_search';
  label: string;
  query?: string;
};

function parseVoiceCommand(command: string): ApprovedVoiceAction | null {
  const text = command.trim().replace(/[.!?]+$/, '');
  if (!text || text.length > 300) return null;

  if (/\bdesktop\s+folder\b/i.test(text) && /\b(open|show|thira|thirakka)\b/i.test(text)) {
    return { id: 'open_desktop_folder', label: 'Open the Desktop folder in File Explorer' };
  }
  if (
    /^(?:please\s+)?(?:show|open|display)\s+(?:the\s+)?desktop$/i.test(text) ||
    /\bdesktop\b.*\b(?:kaatu|kattu|kaami|open\s+pannu|thira)\b/i.test(text)
  ) {
    return { id: 'show_desktop', label: 'Show the Windows desktop (Win+D)' };
  }
  if (
    /^(?:please\s+)?(?:open|launch)\s+(?:my\s+)?(?:gmail|mail|email)$/i.test(text) ||
    /\b(?:gmail|mail|email)\b.*\b(?:open|thira|thirakka|pannu)\b/i.test(text)
  ) {
    return { id: 'open_gmail', label: 'Open Gmail in your default browser' };
  }

  const youtubePatterns = [
    /^(?:please\s+)?(?:play|search)\s+(.+?)\s+(?:on|in)\s+youtube$/i,
    /^youtube\s+(?:la|l)\s+(.+?)\s+(?:play(?:\s+pannu)?|pannu|podu)$/i,
    /^(.+?)\s+youtube\s+(?:la|l)\s+(?:play(?:\s+pannu)?|pannu|podu)$/i
  ];
  for (const pattern of youtubePatterns) {
    const match = text.match(pattern);
    const query = match?.[1]?.trim();
    if (query && query.length <= 160) {
      return {
        id: 'youtube_search',
        label: `Search YouTube for “${query}”`,
        query
      };
    }
  }
  return null;
}

function VoiceTool() {
  const [transcript, setTranscript] = useState('');
  const [spokenText, setSpokenText] = useState('');
  const [language, setLanguage] = useState('en-IN');
  const [listening, setListening] = useState(false);
  const [error, setError] = useState('');
  const [pendingAction, setPendingAction] = useState<ApprovedVoiceAction | null>(null);
  const [actionResult, setActionResult] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const recognitionRef = useRef<RecognitionInstance | null>(null);
  function reviewCommand(command: string) {
    setTranscript(command);
    setActionResult('');
    const action = parseVoiceCommand(command);
    setPendingAction(action);
    setError(action ? '' : 'I could not match that to an approved action. Try “open Gmail”, “show desktop”, or “play [song] on YouTube”.');
  }
  function listen() {
    const speechWindow = window as SpeechWindow;
    const Recognition = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setError('Speech recognition is not supported in this browser. Try a current version of Chrome or Edge.');
      return;
    }
    setError('');
    const recognition = new Recognition();
    recognition.lang = language;
    recognition.onresult = event => {
      const heard = Array.from(event.results).map(result => result[0]?.transcript ?? '').join(' ');
      reviewCommand(heard);
    };
    recognition.onerror = () => {
      setError('Microphone recognition failed. Check browser microphone permission and try again.');
      setListening(false);
    };
    recognition.onend = () => {
      recognitionRef.current = null;
      setListening(false);
    };
    try {
      recognitionRef.current = recognition;
      recognition.start();
      setListening(true);
    } catch {
      recognitionRef.current = null;
      setError('Could not start speech recognition. Check microphone permissions.');
      setListening(false);
    }
  }
  function stopListening() {
    recognitionRef.current?.stop();
    recognitionRef.current = null;
    setListening(false);
  }
  function speak() {
    if (!('speechSynthesis' in window) || !spokenText.trim()) {
      setError(spokenText.trim() ? 'Speech synthesis is not supported in this browser.' : 'Enter text to speak.');
      return;
    }
    setError('');
    const utterance = new SpeechSynthesisUtterance(spokenText);
    utterance.lang = language;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }
  async function confirmAction() {
    if (!pendingAction || actionBusy) return;
    setActionBusy(true);
    setError('');
    try {
      const { invoke, isTauri } = await import('@tauri-apps/api/core');
      if (!isTauri()) {
        throw new Error('System control works only in the installed KORA Windows desktop app, not in this browser page.');
      }
      const result = await invoke<string>('execute_voice_action', {
        action: pendingAction.id,
        query: pendingAction.query ?? null
      });
      setActionResult(result);
      setPendingAction(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The approved system action failed.');
    } finally {
      setActionBusy(false);
    }
  }
  return <section className="tool-panel">
    <div className="tool-heading"><Mic size={20}/><div><h2>Voice Assistant</h2><p>Speak English or Tamil/Tanglish commands. KORA only performs listed actions after you confirm them.</p></div></div>
    <div className="tool-form">
      <label>Speech language<select value={language} onChange={event => setLanguage(event.target.value)}><option value="en-IN">English (India)</option><option value="ta-IN">Tamil</option><option value="en-US">English (US)</option><option value="hi-IN">Hindi</option></select></label>
      <div className="quick-actions"><button className="primary-button" onClick={listen} disabled={listening}><Mic size={15}/>{listening ? 'Listening…' : 'Start listening'}</button>{listening && <button className="secondary-button" onClick={stopListening}>Stop listening</button>}</div>
      <label>Voice command or transcript<textarea value={transcript} onChange={event => setTranscript(event.target.value)} rows={3} placeholder="Try: “open Gmail”, “show desktop”, or “YouTube la Naatu Naatu play pannu”."/></label>
      <div className="quick-actions"><button className="secondary-button" onClick={() => reviewCommand(transcript)} disabled={!transcript.trim()}><Play size={14}/> Review command</button></div>
      <p className="muted">Approved actions: show Windows desktop, open Desktop folder, open Gmail, and search YouTube. Songs open search results; choose a result to play. Unknown commands never run.</p>
      {pendingAction && <div className="tool-result action-confirmation"><h3>Confirm before opening</h3><p>{pendingAction.label}</p><div className="quick-actions"><button className="primary-button" onClick={() => void confirmAction()} disabled={actionBusy}>{actionBusy ? 'Opening…' : 'Confirm & open'}</button><button className="secondary-button" onClick={() => setPendingAction(null)} disabled={actionBusy}>Cancel</button></div></div>}
      {actionResult && <p className="success-text" role="status">{actionResult}</p>}
      <label>Text to speak<textarea value={spokenText} onChange={event => setSpokenText(event.target.value)} rows={4} placeholder="Type a message for KORA to read aloud."/></label>
      <button className="secondary-button" onClick={speak}><Volume2 size={15}/> Speak text</button>
    </div>
    {error && <p className="tool-error" role="alert">{error}</p>}
  </section>;
}

function DevicesTool() {
  const [permission, setPermission] = useState(
    typeof Notification === 'undefined' ? 'unsupported' : Notification.permission
  );
  async function enableNotifications() {
    if (typeof Notification === 'undefined') {
      setPermission('unsupported');
      return;
    }
    setPermission(await Notification.requestPermission());
  }
  return <section className="tool-panel">
    <div className="tool-heading"><Smartphone size={20}/><div><h2>Connected Devices</h2><p>Manage browser permissions for this device.</p></div></div>
    <RemoteDesktopTool/>
    <div className="tool-card device-card"><span>THIS BROWSER</span><strong>{navigator.platform || 'Current device'}</strong><small>{window.isSecureContext ? 'Secure browser context' : 'Microphone and notifications require a secure context.'}</small></div>
    <div className="tool-card device-card"><span>NOTIFICATIONS</span><strong>{permission}</strong><small>Browser notification permission for KORA.</small>{permission === 'default' && <button className="secondary-button" onClick={() => void enableNotifications()}>Enable notifications</button>}</div>
    <div className="tool-card device-card"><span>REMOTE PAIRING</span><strong>Not connected</strong><small>Secure device pairing and remote actions are not implemented. KORA will not claim another device is paired.</small></div>
  </section>;
}

type PairingInfo = { pairing_id: string; name: string; state: 'pending_approval' | 'paired' };

function RemoteDesktopTool() {
  const [desktopApp, setDesktopApp] = useState(false);
  const [desktopId, setDesktopId] = useState(() => window.localStorage.getItem('kora.remoteDesktopId') ?? '');
  const [desktopToken, setDesktopToken] = useState(() => window.localStorage.getItem('kora.remoteDesktopToken') ?? '');
  const [pairingCode, setPairingCode] = useState('');
  const [pairingExpiry, setPairingExpiry] = useState(0);
  const [pairings, setPairings] = useState<PairingInfo[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void import('@tauri-apps/api/core').then(({ isTauri }) => {
      if (active) setDesktopApp(isTauri());
    }).catch(reason => {
      console.error('Could not inspect the KORA desktop runtime.', reason);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!desktopApp || !desktopToken) return;
    let active = true;
    let busyPolling = false;
    const poll = async () => {
      if (!active || busyPolling) return;
      busyPolling = true;
      try {
        const response = await fetch(apiUrl('/api/v1/remote/desktops/pairings'), {
          headers: apiHeaders({ Authorization: `Bearer ${desktopToken}` })
        });
        if (!response.ok) throw new Error(`Pairing status returned ${response.status}`);
        const data = await response.json();
        if (active) setPairings(data.pairings ?? []);
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not load paired phones.');
      } finally {
        busyPolling = false;
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 4000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [desktopApp, desktopToken]);

  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(apiUrl(path), {
      ...init,
      headers: apiHeaders({ ...(init.headers as Record<string, string> | undefined) })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status}).`);
    return data as T;
  }

  async function connectDesktop() {
    if (!desktopApp) {
      setError('Install and open the KORA Windows desktop app to pair a phone.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      let id = desktopId;
      let token = desktopToken;
      if (!id || !token) {
        const registered = await request<{ desktop_id: string; desktop_token: string }>('/api/v1/remote/desktops', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: 'My Windows PC' })
        });
        id = registered.desktop_id;
        token = registered.desktop_token;
        setDesktopId(id);
        setDesktopToken(token);
        window.localStorage.setItem('kora.remoteDesktopId', id);
        window.localStorage.setItem('kora.remoteDesktopToken', token);
      }
      const started = await request<{ code: string; expires_in_seconds: number }>(
        `/api/v1/remote/desktops/${id}/pairings`,
        { method: 'POST', headers: { Authorization: `Bearer ${token}` } }
      );
      setPairingCode(started.code);
      setPairingExpiry(started.expires_in_seconds);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not start desktop pairing.');
    } finally {
      setBusy(false);
    }
  }

  async function pairingDecision(pairingId: string, decision: 'approve' | 'reject' | 'revoke') {
    if (!desktopToken) return;
    setError('');
    try {
      const method = decision === 'revoke' ? 'DELETE' : 'POST';
      await request(`/api/v1/remote/desktops/pairings/${pairingId}${decision === 'revoke' ? '' : `/${decision}`}`, {
        method,
        headers: { Authorization: `Bearer ${desktopToken}` }
      });
      const response = await request<{ pairings: PairingInfo[] }>('/api/v1/remote/desktops/pairings', {
        headers: { Authorization: `Bearer ${desktopToken}` }
      });
      setPairings(response.pairings);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not update the pairing.');
    }
  }

  return <div className="tool-result remote-control-card">
    <div className="tool-heading"><Laptop size={18}/><div><h3>Remote Windows control</h3><p>Secure relay · phone actions require confirmation · PC approves every new phone.</p></div></div>
    {!desktopApp && <p className="muted">Pairing must be started in the installed KORA Windows desktop app, not the browser.</p>}
    {desktopApp && <button className="primary-button" disabled={busy} onClick={() => void connectDesktop()}>{busy ? 'Connecting…' : desktopToken ? 'Create phone pairing code' : 'Connect this PC'}</button>}
    {pairingCode && <p className="pairing-code"><strong>Enter this code on your phone (expires in {Math.round(pairingExpiry / 60)} minutes):</strong><br/>{pairingCode}</p>}
    {pairings.map(pairing => <div className="pairing-row" key={pairing.pairing_id}>
      <span>{pairing.name} · {pairing.state === 'paired' ? 'Paired' : 'Needs approval'}</span>
      {pairing.state === 'pending_approval'
        ? <><button className="primary-button" onClick={() => void pairingDecision(pairing.pairing_id, 'approve')}>Approve phone</button><button className="secondary-button" onClick={() => void pairingDecision(pairing.pairing_id, 'reject')}>Reject</button></>
        : <button className="secondary-button" onClick={() => void pairingDecision(pairing.pairing_id, 'revoke')}>Revoke</button>}
    </div>)}
    {error && <p className="tool-error" role="alert">{error}</p>}
  </div>;
}

function AgentsTool({ onNavigate }: Props) {
  const agents: { name: string; description: string; page: WorkspacePage; icon: typeof Search }[] = [
    { name: 'Research assistant', description: 'Search the web, record your sources, and summarize notes.', page: 'Research', icon: Search },
    { name: 'Data analyst', description: 'Inspect CSV files locally and calculate basic statistics.', page: 'Analytics', icon: Activity },
    { name: 'Document assistant', description: 'Draft reusable documents and export them to your device.', page: 'Documents', icon: FileText }
  ];
  return <section className="tool-panel">
    <div className="tool-heading"><Bot size={20}/><div><h2>AI Agents</h2><p>Open working tools. No agent can run commands or control your device.</p></div></div>
    <div className="tool-grid">{agents.map(({ name, description, page, icon: Icon }) => <article className="tool-card agent-card" key={name}><Icon size={20}/><strong>{name}</strong><small>{description}</small><button className="secondary-button" onClick={() => onNavigate(page)}>Open tool <ExternalLink size={14}/></button></article>)}</div>
  </section>;
}

function SettingsTool({ online, providerName, providerModel, providerType }: Props) {
  const [copied, setCopied] = useState(false);
  const [apiBaseUrl, setApiBaseUrl] = useState(getApiBaseUrl);
  const [apiToken, setApiToken] = useState(getApiToken);
  const [saved, setSaved] = useState(false);
  async function copySetup(provider: 'ollama' | 'gemini' | 'cloudflare') {
    const configuration = provider === 'gemini'
      ? 'KORA_PROVIDER=gemini\nKORA_GEMINI_API_KEY=put-your-key-here\nKORA_GEMINI_MODEL=gemini-2.5-flash'
      : provider === 'cloudflare'
        ? 'KORA_IMAGE_PROVIDER=cloudflare\nKORA_CLOUDFLARE_ACCOUNT_ID=put-your-account-id-here\nKORA_CLOUDFLARE_API_TOKEN=put-your-workers-ai-token-here\nKORA_CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-1-schnell'
        : 'KORA_PROVIDER=ollama\nKORA_OLLAMA_MODEL=llama3.2';
    await navigator.clipboard.writeText(configuration);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }
  return <section className="tool-panel">
    <div className="tool-heading"><Sparkles size={20}/><div><h2>Settings & status</h2><p>Local development configuration and privacy information.</p></div></div>
    <div className="tool-grid">
      <div className="tool-card"><span>API</span><strong>{online ? 'Connected' : 'Offline'}</strong><small>{apiBaseUrl}</small></div>
      <div className="tool-card"><span>ACTIVE MODEL</span><strong>{providerName || 'Unavailable'}</strong><small>{providerType} · {providerModel}</small></div>
      <div className="tool-card"><span>HISTORY LIMIT</span><strong>20 messages</strong><small>Set KORA_CHAT_HISTORY_LIMIT in backend environment.</small></div>
    </div>
    <form className="tool-form tool-result" onSubmit={event => {
      event.preventDefault();
      saveApiSettings(apiBaseUrl, apiToken);
      setSaved(true);
      window.setTimeout(() => window.location.reload(), 500);
    }}>
      <h3>Hosted API connection</h3>
      <p>For a Render deployment, enter its HTTPS service URL and the private API token configured in Render. These values stay in this browser’s local storage; never place the token in source code.</p>
      <label>API URL<input value={apiBaseUrl} onChange={event => setApiBaseUrl(event.target.value)} placeholder="https://your-kora-service.onrender.com" type="url" required/></label>
      <label>Private API token<input value={apiToken} onChange={event => setApiToken(event.target.value)} type="password" autoComplete="off" placeholder="Paste the Render KORA_API_TOKEN here"/></label>
      <button className="primary-button" type="submit">{saved ? 'Saved — refreshing…' : 'Save API connection'}</button>
    </form>
    <div className="tool-result"><h3>Provider setup</h3><p>For free hosted image generation, set KORA_IMAGE_PROVIDER=cloudflare and add your Cloudflare account ID and API token to apps/backend/.env. The token needs Workers AI Read and Workers AI Edit permissions. Keep it private; never paste it into chat or a VITE_ variable. Gemini image generation requires a paid Google tier.</p><div className="quick-actions"><button className="secondary-button" onClick={() => void copySetup('cloudflare')}><Save size={14}/>{copied ? 'Copied' : 'Copy Cloudflare image setup'}</button><button className="secondary-button" onClick={() => void copySetup('gemini')}><Save size={14}/>Copy Gemini chat setup</button><button className="secondary-button" onClick={() => void copySetup('ollama')}><Save size={14}/>Copy local setup</button></div></div>
  </section>;
}

export default function WorkspaceTools(props: Props) {
  switch (props.page) {
    case 'Overview': return <Overview {...props}/>;
    case 'Research': return <ResearchTool/>;
    case 'Analytics': return <AnalyticsTool/>;
    case 'Documents': return <DocumentsTool/>;
    case 'Creative Studio': return <CreativeTool/>;
    case 'Flowcharts': return <FlowchartTool/>;
    case 'Voice Assistant': return <VoiceTool/>;
    case 'Connected Devices': return <DevicesTool/>;
    case 'AI Agents': return <AgentsTool {...props}/>;
    case 'Settings': return <SettingsTool {...props}/>;
    case 'KORA Brain': return null;
  }
}
