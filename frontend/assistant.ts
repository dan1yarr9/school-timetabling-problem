export interface AssistantContext {
  dataset: string;
  run_id: string;
  class_id: string;
  live_id?: string;
  focus?: 'school';
  school_class?: string;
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
  onAvailability: (available: boolean) => void;
}) {
  const host = document.createElement('section');
  host.id = 'ai-panel';
  host.className = 'assistant-workspace';
  host.setAttribute('aria-labelledby', 'ai-heading');
  host.innerHTML = `
    <header class="view-title page-heading">
      <div class="page-heading-copy">
        <span class="small-label">Gemini</span>
        <h1 id="ai-heading">AI көмекші</h1>
        <p class="view-description">Кесте, solver немесе таңдалған нәтиже туралы қазақша сұраңыз.</p>
      </div>
      <a id="ai-back" class="button" href="#overview">← Зерттеу</a>
    </header>
    <div class="assistant-layout">
      <div class="assistant-conversation">
        <div id="ai-empty" class="assistant-empty">
          <span aria-hidden="true">✦</span>
          <h2>Кестені бірге талдайық.</h2>
          <p>Дайын сұрақты таңдаңыз немесе өз сұрағыңызды жазыңыз.</p>
        </div>
        <div id="ai-messages" class="assistant-messages" role="log" aria-label="Сөйлесу" aria-live="polite" aria-relevant="additions"></div>
        <p id="ai-status" class="assistant-status" role="status"></p>
        <form id="ai-form" class="assistant-form">
          <label for="ai-input" class="sr-only">AI көмекшіге сұрақ</label>
          <textarea id="ai-input" rows="2" maxlength="2000" placeholder="Мысалы, F көрсеткіші нені білдіреді?"></textarea>
          <button id="ai-send" class="primary" type="submit">Жіберу <span aria-hidden="true">↗</span></button>
        </form>
      </div>
      <aside class="assistant-context">
        <h2>Таңдалған деректер</h2>
        <p id="ai-context"></p>
        <h2>Неден бастауға болады?</h2>
        <div class="assistant-questions">
          <button type="button" data-question="Мектеп пилотының негізгі нәтижесін нақты сандармен түсіндір.">Негізгі нәтиже <span aria-hidden="true">↗</span></button>
          <button type="button" data-question="CP-SAT пилоттағы кестенің оңтайлы екенін қалай дәлелдеді? Бұл дәлелдің шегі қандай?">Оңтайлылық дәлелі <span aria-hidden="true">↗</span></button>
          <button type="button" data-question="11 «Б» сыныбында B неге өсті, ал F неге төмендеді?">11 «Б» сыныбы <span aria-hidden="true">↗</span></button>
          <button type="button" data-question="Неліктен негізгі нәтиже 18,72%, ал модельдік тәжірибелердің медианасы 30,41%?">18,72% және 30,41% <span aria-hidden="true">↗</span></button>
          <button type="button" data-question="Жаңа CP-SAT есептеуін 60 секундқа ұсын.">Есептеу ұсын <span aria-hidden="true">↗</span></button>
        </div>
      </aside>
    </div>`;
  const el = <T extends HTMLElement>(selector: string) =>
    host.querySelector<T>(selector)!;
  const back = el<HTMLAnchorElement>('#ai-back');
  const input = el<HTMLTextAreaElement>('#ai-input');
  const send = el<HTMLButtonElement>('#ai-send');
  const messages = el<HTMLElement>('#ai-messages');
  const empty = el<HTMLElement>('#ai-empty');
  const status = el<HTMLElement>('#ai-status');
  let available: boolean | null = null;
  let busy = false;
  let fingerprint = '';
  let version = 0;
  let request: AbortController | null = null;
  let statusRequest: AbortController | null = null;
  let history: { role: string; text: string }[] = [];

  function controls() {
    input.disabled = !available || busy;
    send.disabled = !available || busy || !input.value.trim();
    host
      .querySelectorAll<HTMLButtonElement>('[data-question], .ai-run')
      .forEach((button) => (button.disabled = !available || busy));
    empty.hidden = messages.childElementCount > 0;
  }
  function setAvailability(next: boolean) {
    if (available === next) return;
    available = next;
    controls();
    options.onAvailability(next);
  }
  function contextLabel(context: AssistantContext) {
    if (context.focus === 'school') return `Мектеп пилоты · ${context.school_class ?? ''}`;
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
      status.textContent = '';
      controls();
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
    statusRequest?.abort();
    statusRequest = null;
    busy = true;
    request = new AbortController();
    const controller = request;
    input.value = '';
    const questionItem = bubble('user', question);
    status.textContent = 'Нақты нәтижелерге сүйеніп жауап дайындауда…';
    controls();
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
      const payload = await response.json();
      if (currentVersion !== version || controller.signal.aborted) return;
      if (!response.ok) {
        if (response.status === 400 || response.status === 409) {
          status.textContent = payload.error || 'Сұрақты қайта жазыңыз.';
          input.value = question;
          questionItem.remove();
          return;
        }
        throw new Error('Unavailable');
      }
      const reply = payload as Reply;
      if (
        typeof reply.answer !== 'string' || !reply.answer.trim() ||
        !reply.source || typeof reply.source.run_id !== 'string'
      )
        throw new Error('Invalid response');
      const proposal = reply.proposal;
      if (proposal && (
        !['A', 'B'].includes(proposal.preset) ||
        ![60, 600].includes(proposal.time_limit)
      )) throw new Error('Invalid proposal');
      const item = bubble('model', reply.answer, reply.source);
      history.push(
        { role: 'user', text: question },
        { role: 'model', text: reply.answer },
      );
      history = history.slice(-8);
      if (proposal) {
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
      status.textContent = '';
    } catch {
      if (currentVersion !== version) return;
      input.value = question;
      questionItem.remove();
      status.textContent = '';
      if (!controller.signal.aborted) setAvailability(false);
    } finally {
      if (currentVersion === version) {
        busy = false;
        request = null;
        controls();
      }
    }
  }
  input.oninput = controls;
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
    if (!navigator.onLine || statusRequest || busy) return;
    const controller = new AbortController();
    statusRequest = controller;
    let reachable = false;
    try {
      const response = await fetch('/api/assistant/status', {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        cache: 'no-store',
      });
      reachable = response.ok && (await response.json())?.available === true;
    } catch {
      // The next poll can restore the assistant after a failed request.
    } finally {
      if (statusRequest === controller) {
        statusRequest = null;
        setAvailability(reachable && navigator.onLine);
      }
    }
  }
  window.addEventListener('offline', () => {
    statusRequest?.abort();
    statusRequest = null;
    request?.abort();
    setAvailability(false);
  });
  window.addEventListener('online', () => void check());
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) void check();
  });
  setInterval(() => {
    if (!document.hidden) void check();
  }, 30000);
  return {
    get availability() { return available; },
    check: () => navigator.onLine ? check() : setAvailability(false),
    show(container: HTMLElement, sourceRoute: string, sourceName: string) {
      back.href = `#${sourceRoute}`;
      back.textContent = `← ${sourceName}`;
      contextChanged();
      if (host.parentElement !== container) container.replaceChildren(host);
    },
  };
}
