export interface AssistantContext {
  dataset: string;
  run_id: string;
  class_id: string;
  live_id?: string;
}
interface Proposal {
  preset: string;
  time_limit: number;
  instance: string;
  backend: string;
}
interface Reply {
  answer: string;
  proposal: Proposal | null;
  source: AssistantContext;
}
export function mountAssistant(options: {
  context: () => AssistantContext;
  onRun: (preset: string, limit: number) => Promise<void>;
}) {
  const host = document.createElement('div');
  host.className = 'assistant';
  host.innerHTML = `
    <section id="ai-panel" class="assistant-panel" aria-label="AI көмекші" hidden>
      <header class="assistant-heading">
        <div><strong>Кестені бірге түсінейік</strong><small>Gemini · AI көмекші</small></div>
        <button id="ai-close" type="button" aria-label="AI чатты жабу">×</button>
      </header>
      <p class="assistant-intro">Нәтиже нені білдіреді? Қай әдіс тиімді? Нақты есептеулерге сүйеніп түсіндіремін.</p>
      <p id="ai-context" class="assistant-context"></p>
      <div id="ai-messages" class="assistant-messages" role="log" aria-label="Сөйлесу" aria-live="polite" aria-relevant="additions"></div>
      <div class="assistant-questions">
        <button type="button" data-question="Таңдалған нәтижені түсіндір. Оның мектеп кестесін құрудағы пайдасы қандай?">Нәтижені түсіндір</button>
        <button type="button" data-question="Осы деректер жиынындағы benchmark нені көрсетеді? Нақты сандармен түсіндір.">Benchmark туралы</button>
        <button type="button" data-question="P1 саясаты бар жаңа CP-SAT есептеуін 60 секундқа ұсын.">Есептеу ұсын</button>
      </div>
      <p id="ai-status" class="assistant-status" role="status">Байланыс тексерілуде…</p>
      <form id="ai-form" class="assistant-form">
        <label for="ai-input" class="sr-only">AI көмекшіге сұрақ</label>
        <textarea id="ai-input" rows="2" maxlength="2000" placeholder="Кесте туралы сұраңыз…" disabled></textarea>
        <button id="ai-send" class="primary" type="submit" disabled>Жіберу</button>
      </form>
      <p class="assistant-footnote">Есептеуді solver орындайды. AI тек түсіндіреді.</p>
    </section>
    <div class="assistant-launcher">
      <button id="ai-retry" class="assistant-retry" type="button" aria-label="AI байланысын қайта тексеру">Қайта тексеру</button>
      <button id="ai-toggle" type="button" aria-controls="ai-panel" aria-expanded="false" disabled>AI тексерілуде…</button>
    </div>`;
  document.body.append(host);
  const el = <T extends HTMLElement>(selector: string) =>
    host.querySelector<T>(selector)!;
  const panel = el<HTMLElement>('#ai-panel');
  const toggle = el<HTMLButtonElement>('#ai-toggle');
  const input = el<HTMLTextAreaElement>('#ai-input');
  const send = el<HTMLButtonElement>('#ai-send');
  const messages = el<HTMLElement>('#ai-messages');
  const status = el<HTMLElement>('#ai-status');
  const retry = el<HTMLButtonElement>('#ai-retry');
  let available = false;
  let busy = false;
  let checking = false;
  let fingerprint = '';
  let version = 0;
  let request: AbortController | null = null;
  let history: { role: string; text: string }[] = [];

  function controls(message?: string) {
    toggle.disabled = !available;
    toggle.textContent = available ? 'AI көмекші' : 'AI қолжетімсіз';
    toggle.title = available
      ? 'Нәтижені қазақша түсіндіру'
      : 'AI уақытша өшірулі. Кесте мен solver қолжетімді.';
    retry.hidden = available;
    retry.disabled = checking || !navigator.onLine;
    input.disabled = !available || busy;
    send.disabled = !available || busy;
    send.textContent = busy ? 'Күтіңіз…' : 'Жіберу';
    host
      .querySelectorAll<HTMLButtonElement>('[data-question], .ai-run')
      .forEach((button) => (button.disabled = !available || busy));
    if (message) status.textContent = message;
    panel.setAttribute('aria-busy', String(busy));
  }
  function close() {
    panel.hidden = true;
    toggle.setAttribute('aria-expanded', 'false');
    if (!toggle.disabled) toggle.focus();
  }
  toggle.onclick = () => {
    if (!available) return;
    contextChanged();
    panel.hidden = !panel.hidden;
    toggle.setAttribute('aria-expanded', String(!panel.hidden));
    if (!panel.hidden && !busy) input.focus();
  };
  el<HTMLButtonElement>('#ai-close').onclick = close;
  host.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') close();
  });
  function contextLabel(context: AssistantContext) {
    const source = context.live_id
      ? `Live run · ${context.dataset === 'revised' ? 'P1' : 'тарихи'}`
      : context.dataset === 'revised'
        ? 'Revised P1'
        : 'Жарияланған benchmark';
    return `${source} · ${context.live_id ? context.live_id.slice(0, 8) : context.run_id} · ${context.class_id}`;
  }
  function contextChanged() {
    const context = options.context();
    const next = JSON.stringify(context);
    el<HTMLElement>('#ai-context').textContent = contextLabel(context);
    if (next !== fingerprint) {
      fingerprint = next;
      version++;
      request?.abort();
      request = null;
      busy = false;
      history = [];
      messages.replaceChildren();
      controls(
        available ? 'Таңдалған деректер бойынша жауап беремін.' : undefined,
      );
    }
    return context;
  }
  function bubble(role: string, text: string, context?: AssistantContext) {
    const item = document.createElement('div');
    item.className = `assistant-message ${role === 'user' ? 'from-user' : 'from-ai'}`;
    const label = document.createElement('small');
    label.textContent = role === 'user' ? 'Сіз' : 'AI көмекші';
    const content = document.createElement('p');
    content.textContent = text;
    item.append(label, content);
    if (context) {
      const source = document.createElement('small');
      source.className = 'assistant-source';
      source.textContent = contextLabel(context);
      item.append(source);
    }
    messages.append(item);
    messages.scrollTop = messages.scrollHeight;
    return item;
  }
  async function ask(question: string) {
    if (!available || busy || !question.trim()) return;
    const context = contextChanged();
    const currentVersion = version;
    busy = true;
    request = new AbortController();
    const controller = request;
    input.value = '';
    bubble('user', question);
    controls('Нақты нәтижелерге сүйеніп жауап дайындауда…');
    try {
      const response = await fetch('/api/assistant/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.any([
          controller.signal,
          AbortSignal.timeout(27000),
        ]),
        body: JSON.stringify({ ...context, message: question, history }),
      });
      if (currentVersion !== version) return;
      const payload = await response.json();
      if (!response.ok) {
        if (response.status === 400 || response.status === 409) {
          status.textContent = payload.error || 'Сұрақты қайта жазыңыз.';
          input.value = question;
          return;
        }
        throw new Error('Unavailable');
      }
      const reply = payload as Reply;
      if (typeof reply.answer !== 'string' || !reply.source)
        throw new Error('Invalid response');
      const item = bubble('model', reply.answer, reply.source);
      history.push(
        { role: 'user', text: question },
        { role: 'model', text: reply.answer },
      );
      history = history.slice(-8);
      if (reply.proposal) {
        const proposal = reply.proposal;
        if (
          !['A', 'B'].includes(proposal.preset) ||
          ![60, 600].includes(proposal.time_limit)
        )
          throw new Error('Invalid proposal');
        const details = document.createElement('div');
        details.className = 'assistant-proposal';
        const label = document.createElement('p');
        label.textContent = `${proposal.instance} · ${proposal.backend} · ${proposal.time_limit} s · P1`;
        const action = document.createElement('button');
        action.type = 'button';
        action.className = 'primary ai-run';
        action.textContent = 'Есептеуді бастау';
        action.onclick = async () => {
          if (!available || busy) return;
          action.disabled = true;
          try {
            await options.onRun(proposal.preset, proposal.time_limit);
            close();
          } catch {
            status.textContent =
              'Алдымен ағымдағы есептеуді аяқтаңыз немесе тоқтатыңыз.';
          } finally {
            action.disabled = !available;
          }
        };
        details.append(label, action);
        item.append(details);
      }
      messages.scrollTop = messages.scrollHeight;
      status.textContent = 'Жауап дайын · деректер көзі төменде көрсетілген.';
    } catch {
      if (controller.signal.aborted || currentVersion !== version) return;
      available = false;
      input.value = question;
      controls(
        'Байланыс үзілді. AI чат уақытша өшірулі. Кесте мен solver жұмыс істейді.',
      );
    } finally {
      if (currentVersion === version) {
        busy = false;
        request = null;
        controls();
      }
    }
  }
  el<HTMLFormElement>('#ai-form').onsubmit = (event) => {
    event.preventDefault();
    void ask(input.value.trim());
  };
  host
    .querySelectorAll<HTMLButtonElement>('[data-question]')
    .forEach(
      (button) => (button.onclick = () => void ask(button.dataset.question!)),
    );
  async function check() {
    if (checking || busy) return;
    if (!navigator.onLine) {
      available = false;
      controls('Байланыс жоқ. AI чат уақытша өшірулі.');
      return;
    }
    checking = true;
    controls();
    try {
      const response = await fetch('/api/assistant/status', {
        signal: AbortSignal.timeout(6500),
        cache: 'no-store',
      });
      const payload = await response.json();
      available = response.ok && payload.available === true && navigator.onLine;
    } catch {
      available = false;
    } finally {
      checking = false;
      controls(
        available
          ? 'AI дайын · нәтижені сұраңыз.'
          : 'AI уақытша өшірулі. Кесте мен solver жұмыс істейді.',
      );
    }
  }
  retry.onclick = () => void check();
  window.addEventListener('offline', () => {
    available = false;
    request?.abort();
    busy = false;
    controls('Байланыс жоқ. AI чат уақытша өшірулі.');
  });
  window.addEventListener('online', () => void check());
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) void check();
  });
  setInterval(() => {
    if (!document.hidden) void check();
  }, 30000);
  contextChanged();
  void check();
  return { contextChanged };
}
