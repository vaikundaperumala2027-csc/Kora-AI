import { useEffect, useState } from 'react';
import {
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import * as SecureStore from 'expo-secure-store';

const API_URL_KEY = 'kora.apiUrl';
const API_TOKEN_KEY = 'kora.apiToken';
const MOBILE_TOKEN_KEY = 'kora.mobileToken';
const PENDING_PAIR_KEY = 'kora.pendingPair';

type PendingPair = {
  pairingId: string;
  pollSecret: string;
  mobileToken: string;
};

type Action = 'show_desktop' | 'open_desktop_folder' | 'open_gmail' | 'youtube_search';

const actions: { id: Action; label: string; description: string }[] = [
  { id: 'show_desktop', label: 'Show desktop', description: 'Minimize windows and show the Windows desktop.' },
  { id: 'open_desktop_folder', label: 'Open Desktop folder', description: 'Open the Desktop folder in File Explorer.' },
  { id: 'open_gmail', label: 'Open Gmail', description: 'Open Gmail in the default browser.' },
  { id: 'youtube_search', label: 'Search YouTube', description: 'Search for a song; select a result on the PC to play it.' },
];

export default function Home() {
  const [apiUrl, setApiUrl] = useState('');
  const [apiToken, setApiToken] = useState('');
  const [pairCode, setPairCode] = useState('');
  const [song, setSong] = useState('');
  const [mobileToken, setMobileToken] = useState('');
  const [pendingPair, setPendingPair] = useState<PendingPair | null>(null);
  const [activeAction, setActiveAction] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void Promise.all([
      SecureStore.getItemAsync(API_URL_KEY),
      SecureStore.getItemAsync(API_TOKEN_KEY),
      SecureStore.getItemAsync(MOBILE_TOKEN_KEY),
      SecureStore.getItemAsync(PENDING_PAIR_KEY),
    ]).then(([url, token, paired, pending]) => {
      if (!active) return;
      setApiUrl(url ?? '');
      setApiToken(token ?? '');
      setMobileToken(paired ?? '');
      if (pending) setPendingPair(JSON.parse(pending) as PendingPair);
    }).catch(reason => {
      console.error('Could not load KORA mobile settings from secure storage.', reason);
      if (active) setError('Secure settings could not be loaded on this device.');
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!pendingPair || !apiUrl) return;
    let active = true;
    let checking = false;
    const poll = async () => {
      if (checking) return;
      checking = true;
      try {
        const response = await fetch(`${apiUrl.replace(/\/+$/, '')}/api/v1/remote/pairings/${pendingPair.pairingId}`, {
          headers: {
            'X-Kora-Api-Key': apiToken,
            'X-Kora-Poll-Secret': pendingPair.pollSecret,
          },
        });
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not check the pairing.');
        if (!active) return;
        if (data.state === 'paired') {
          await SecureStore.setItemAsync(MOBILE_TOKEN_KEY, pendingPair.mobileToken);
          await SecureStore.deleteItemAsync(PENDING_PAIR_KEY);
          setMobileToken(pendingPair.mobileToken);
          setPendingPair(null);
          setNotice(`Connected to ${data.desktop_name}.`);
        } else if (['rejected', 'expired', 'revoked'].includes(data.state)) {
          await SecureStore.deleteItemAsync(PENDING_PAIR_KEY);
          setPendingPair(null);
          setError(`Phone pairing ${data.state}. Start again from the Windows app.`);
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : 'Pairing check failed.');
      } finally {
        checking = false;
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [apiToken, apiUrl, pendingPair]);

  useEffect(() => {
    if (!activeAction || !mobileToken || !apiUrl) return;
    let active = true;
    let checking = false;
    const poll = async () => {
      if (checking) return;
      checking = true;
      try {
        const response = await fetch(`${apiUrl.replace(/\/+$/, '')}/api/v1/remote/actions/${activeAction}`, {
          headers: { 'X-Kora-Api-Key': apiToken, Authorization: `Bearer ${mobileToken}` },
        });
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not check the action.');
        if (active && ['completed', 'error', 'expired', 'revoked'].includes(data.state)) {
          setNotice(data.result || `Action ${data.state}.`);
          setActiveAction('');
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : 'Action status check failed.');
      } finally {
        checking = false;
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [activeAction, apiToken, apiUrl, mobileToken]);

  async function saveConnection() {
    const normalizedUrl = apiUrl.trim().replace(/\/+$/, '');
    let parsedUrl: URL;
    try {
      parsedUrl = new URL(normalizedUrl);
    } catch {
      setError('Enter an HTTPS Render URL, or localhost for development.');
      return;
    }
    if (parsedUrl.protocol !== 'https:' &&
      !(parsedUrl.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(parsedUrl.hostname))) {
      setError('Enter an HTTPS Render URL, or localhost for development.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await SecureStore.setItemAsync(API_URL_KEY, normalizedUrl);
      await SecureStore.setItemAsync(API_TOKEN_KEY, apiToken.trim());
      setApiUrl(normalizedUrl);
      setNotice('API connection saved securely on this phone.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save the API connection.');
    } finally {
      setBusy(false);
    }
  }

  async function pairPhone() {
    if (!apiUrl || !pairCode.trim() || busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const response = await fetch(`${apiUrl.replace(/\/+$/, '')}/api/v1/remote/pair`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Kora-Api-Key': apiToken },
        body: JSON.stringify({ code: pairCode.trim(), name: 'KORA mobile' }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Pairing failed.');
      const pending = {
        pairingId: data.pairing_id,
        pollSecret: data.poll_secret,
        mobileToken: data.mobile_token,
      } as PendingPair;
      await SecureStore.setItemAsync(PENDING_PAIR_KEY, JSON.stringify(pending));
      setPendingPair(pending);
      setPairCode('');
      setNotice('Request sent. Approve this phone in KORA on the Windows PC.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Pairing failed.');
    } finally {
      setBusy(false);
    }
  }

  async function enqueueAction(action: Action) {
    if (!mobileToken || busy) return;
    const query = action === 'youtube_search' ? song.trim() : undefined;
    if (action === 'youtube_search' && !query) {
      setError('Enter a song or artist to search on YouTube.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const response = await fetch(`${apiUrl.replace(/\/+$/, '')}/api/v1/remote/actions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Kora-Api-Key': apiToken,
          Authorization: `Bearer ${mobileToken}`,
        },
        body: JSON.stringify({ action, query }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not send the action.');
      setActiveAction(data.action_id);
      setNotice('Action sent to the paired PC. Waiting for its result…');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not send the action.');
    } finally {
      setBusy(false);
    }
  }

  function confirmAction(action: Action) {
    const selected = actions.find(item => item.id === action);
    if (!selected) return;
    Alert.alert(`Confirm: ${selected.label}`, selected.description, [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Send to PC', onPress: () => void enqueueAction(action) },
    ]);
  }

  async function disconnectPhone() {
    await SecureStore.deleteItemAsync(MOBILE_TOKEN_KEY);
    await SecureStore.deleteItemAsync(PENDING_PAIR_KEY);
    setMobileToken('');
    setPendingPair(null);
    setNotice('This phone has been disconnected. Revoke it from the Windows app to invalidate its token.');
  }

  return <ScrollView contentContainerStyle={s.container} keyboardShouldPersistTaps="handled">
    <Text style={s.brand}>✦ KORA AI</Text>
    <Text style={s.title}>Your phone, connected.</Text>
    <Text style={s.subtitle}>Pair securely with your Windows PC through your private Render relay.</Text>

    <View style={s.card}>
      <Text style={s.section}>1 · Connect to your KORA relay</Text>
      <Text style={s.label}>Render API URL</Text>
      <TextInput value={apiUrl} onChangeText={setApiUrl} placeholder="https://your-service.onrender.com" placeholderTextColor="#727d99" autoCapitalize="none" keyboardType="url" style={s.input}/>
      <Text style={s.label}>Private API token</Text>
      <TextInput value={apiToken} onChangeText={setApiToken} placeholder="Paste KORA_API_TOKEN from Render" placeholderTextColor="#727d99" autoCapitalize="none" secureTextEntry style={s.input}/>
      <ActionButton label={busy ? 'Saving…' : 'Save relay connection'} onPress={() => void saveConnection()} disabled={busy}/>
    </View>

    {!mobileToken && <View style={s.card}>
      <Text style={s.section}>2 · Pair this phone</Text>
      <Text style={s.help}>In the Windows KORA app, open Connected Devices → Create phone pairing code. Enter that code here. The PC must approve the request.</Text>
      <TextInput value={pairCode} onChangeText={setPairCode} placeholder="One-time pairing code" placeholderTextColor="#727d99" autoCapitalize="none" style={s.input}/>
      <ActionButton label={pendingPair ? 'Waiting for PC approval…' : 'Request pairing'} onPress={() => void pairPhone()} disabled={busy || !!pendingPair}/>
    </View>}

    {mobileToken && <View style={s.card}>
      <Text style={s.section}>Connected desktop actions</Text>
      <Text style={s.help}>Each button asks you before sending. Only these four fixed actions are supported; no shell commands or arbitrary file access.</Text>
      <TextInput value={song} onChangeText={setSong} placeholder="Song / artist for YouTube" placeholderTextColor="#727d99" style={s.input}/>
      {actions.map(action => <ActionButton key={action.id} label={action.label} onPress={() => confirmAction(action.id)} disabled={busy || !!activeAction || (action.id === 'youtube_search' && !song.trim())}/>)}
      {activeAction ? <Text style={s.help}>Action queued · waiting for your PC</Text> : null}
      <Pressable onPress={() => void disconnectPhone()} style={s.disconnect}><Text style={s.disconnectText}>Disconnect this phone</Text></Pressable>
    </View>}

    {notice ? <Text accessibilityRole="alert" style={s.notice}>{notice}</Text> : null}
    {error ? <Text accessibilityRole="alert" style={s.error}>{error}</Text> : null}
    <Text style={s.footer}>Keep your Render API token private. Remote actions only work while the Windows KORA app is running and connected.</Text>
  </ScrollView>;
}

function ActionButton(props: { label: string; onPress: () => void; disabled?: boolean }) {
  return <Pressable accessibilityRole="button" onPress={props.onPress} disabled={props.disabled} style={({ pressed }) => [s.button, props.disabled && s.disabled, pressed && s.pressed]}>
    <Text style={s.buttonText}>{props.label}</Text>
  </Pressable>;
}

const s = StyleSheet.create({
  container: { flexGrow: 1, backgroundColor: '#0b1020', padding: 22, paddingTop: 64, gap: 14 },
  brand: { color: '#c4aaff', fontSize: 16, fontWeight: '800', letterSpacing: 4, textAlign: 'center' },
  title: { color: '#fff', fontSize: 25, fontWeight: '700', marginTop: 8, textAlign: 'center' },
  subtitle: { color: '#a6aec5', fontSize: 14, lineHeight: 21, textAlign: 'center', marginBottom: 8 },
  card: { backgroundColor: '#121a2d', borderColor: '#303954', borderRadius: 14, borderWidth: 1, padding: 16, gap: 10 },
  section: { color: '#e9e2ff', fontSize: 16, fontWeight: '700', marginBottom: 2 },
  label: { color: '#a6aec5', fontSize: 12, marginTop: 2 },
  help: { color: '#929db7', fontSize: 12, lineHeight: 18 },
  input: { backgroundColor: '#090f1d', borderColor: '#35405d', borderRadius: 8, borderWidth: 1, color: '#edf1ff', fontSize: 14, padding: 12 },
  button: { alignItems: 'center', backgroundColor: '#543e91', borderRadius: 9, marginTop: 4, minHeight: 44, justifyContent: 'center', paddingHorizontal: 12 },
  buttonText: { color: '#fff', fontSize: 13, fontWeight: '700' },
  disabled: { opacity: 0.45 },
  pressed: { opacity: 0.8 },
  disconnect: { alignItems: 'center', padding: 10 },
  disconnectText: { color: '#ffacac', fontSize: 12 },
  notice: { color: '#73e0b1', fontSize: 13, lineHeight: 19, textAlign: 'center' },
  error: { color: '#ff9b9b', fontSize: 13, lineHeight: 19, textAlign: 'center' },
  footer: { color: '#707b96', fontSize: 11, lineHeight: 16, marginTop: 8, textAlign: 'center' },
});
