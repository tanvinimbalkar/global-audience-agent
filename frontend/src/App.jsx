import React, { useState, useRef, useEffect } from 'react';
import { IconSend } from '@tabler/icons-react';
import './App.css';

const SUGGESTIONS = [
  'Which region has the most people?',
  'Compare Europe vs Asia audiences',
  'Top 5 countries by population',
  'Best markets in South America',
];

const NAV_ITEMS = [
  { id: 'chat', icon: '💬', label: 'AI Chat', active: true },
  { id: 'settings', icon: '⚙️', label: 'Settings', active: false },
];

const INITIAL_MESSAGE =
  'Hello! I have access to real-time geographic data for 250 countries across 5 regions. Ask me anything about global markets, audience sizes, or regional targeting strategy.';

function formatPopulation(num) {
  if (!num && num !== 0) return '—';
  if (num >= 1_000_000_000) return `${(num / 1_000_000_000).toFixed(1)}B population`;
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(0)}M population`;
  return `${num.toLocaleString()} population`;
}

function formatAddressable(num) {
  if (!num && num !== 0) return '—';
  if (num >= 1_000_000_000) return `${(num / 1_000_000_000).toFixed(1)}B addressable`;
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(0)}M addressable`;
  return `${num.toLocaleString()} addressable`;
}

function cleanBeforeRecommendation(text) {
  return text
    .replace(/\*\*Concrete [Ss]trategic [Rr]ecommendation:\*\*\s*$/i, '')
    .replace(/Concrete [Ss]trategic [Rr]ecommendation:\s*$/i, '')
    .replace(/Concrete [Ss]trategic\s*$/i, '')
    .replace(/My strategic recommendation is[:\s]*$/i, '')
    .trim();
}

function renderAIText(text) {
  const lower = text.toLowerCase();
  const idx = lower.lastIndexOf('recommendation:');

  if (idx !== -1) {
    const before = cleanBeforeRecommendation(text.slice(0, idx).trim());
    const after = text.slice(idx + 'Recommendation:'.length).trim();
    return (
      <>
        {before && <p>{before}</p>}
        <div className="rec-box">
          <strong>Recommendation:</strong> {after}
        </div>
      </>
    );
  }

  return <p>{text}</p>;
}

function PreFlightPlanner() {
  const [product, setProduct] = useState('');
  const [audience, setAudience] = useState('');
  const [budget, setBudget] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const canSubmit = product.trim() && audience.trim() && budget && !loading;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!canSubmit) return;

    const message = `I am launching a campaign for: ${product.trim()}. My target audience is: ${audience.trim()}. My total budget is $${budget}. Using the available geographic and population data, create a complete market entry strategy. Tell me which regions and specific countries to enter first, in what order, with what budget split percentage for each, and exactly why. Be very specific with numbers.`;

    setLoading(true);
    setResult(null);

    try {
      const res = await fetch('http://localhost:8001/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Request failed');
      }
      setResult(data.response);
    } catch {
      setResult(
        'Sorry, could not reach the agent. Make sure agent-backend is running on port 8001.'
      );
    }
    setLoading(false);
  };

  return (
    <div className="planner-area">
      <form className="planner-form" onSubmit={handleSubmit}>
        <div className="form-group">
          <label className="form-label" htmlFor="planner-product">
            Product type
          </label>
          <input
            id="planner-product"
            type="text"
            className="form-input"
            placeholder="e.g. Premium skincare"
            value={product}
            onChange={(e) => setProduct(e.target.value)}
            disabled={loading}
          />
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="planner-audience">
            Target audience
          </label>
          <input
            id="planner-audience"
            type="text"
            className="form-input"
            placeholder="e.g. Women aged 25-45"
            value={audience}
            onChange={(e) => setAudience(e.target.value)}
            disabled={loading}
          />
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="planner-budget">
            Total budget (USD)
          </label>
          <input
            id="planner-budget"
            type="number"
            className="form-input"
            placeholder="e.g. 500000"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            disabled={loading}
            min="0"
          />
        </div>

        <button type="submit" className="send-btn" disabled={!canSubmit}>
          {loading ? 'Generating…' : 'Generate Strategy'}
        </button>
      </form>

      {(loading || result) && (
        <div className="message-row">
          <div className="avatar avatar-ai">AI</div>
          {loading ? (
            <div className="bubble bubble-ai thinking-bubble">
              <div className="bubble-label">Global Audience Agent</div>
              <div className="thinking-dots">
                <span className="dot" />
                <span className="dot" />
                <span className="dot" />
              </div>
            </div>
          ) : (
            <div className="bubble bubble-ai">
              <div className="bubble-label">Global Audience Agent</div>
              {renderAIText(result)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function App() {
  const [activeTab, setActiveTab] = useState('chat');
  const [messages, setMessages] = useState([{ role: 'ai', text: INITIAL_MESSAGE }]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [metrics, setMetrics] = useState(null);
  const chatEndRef = useRef(null);

  useEffect(() => {
    fetch('http://localhost:8000/summary/regions')
      .then((r) => r.json())
      .then((data) => {
        setMetrics(data);
        setMessages([
          {
            role: 'ai',
            text: `Hello! I have access to real-time geographic data for ${data.total_countries} countries across ${Object.keys(data.regions || {}).length} regions. Ask me anything about global markets, audience sizes, or regional targeting strategy.`,
          },
        ]);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const sendMessage = async (text) => {
    const userText = text || input;
    if (!userText.trim() || loading) return;

    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text: userText.trim() }]);
    setLoading(true);

    try {
      const res = await fetch('http://localhost:8001/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userText.trim() }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Request failed');
      }
      setMessages((prev) => [...prev, { role: 'ai', text: data.response }]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: 'ai',
          text: 'Sorry, could not reach the agent. Make sure agent-backend is running on port 8001.',
        },
      ]);
    }
    setLoading(false);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    sendMessage(input);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  const topRegionPop =
    metrics?.regions?.[metrics.most_populated_region]?.total_population;

  const metricCards = [
    {
      label: 'Total countries',
      value: metrics ? String(metrics.total_countries) : '—',
      sub: `Across ${metrics ? Object.keys(metrics.regions || {}).length : 5} regions`,
      subClass: 'sub-green',
    },
    {
      label: 'Largest market',
      value: metrics?.largest_market?.name || '—',
      sub: metrics ? formatPopulation(metrics.largest_market?.population) : '—',
      subClass: 'sub-green',
    },
    {
      label: 'Top region',
      value: metrics?.most_populated_region || '—',
      sub: metrics ? formatAddressable(topRegionPop) : '—',
      subClass: 'sub-green',
    },
    {
      label: 'Data source',
      value: 'Live',
      sub: 'REST Countries API',
      subClass: 'sub-blue',
    },
  ];

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <div className="logo-title">GAIA</div>
          <div className="logo-sub">Global Audience Intelligence</div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => (
            <div
              key={item.id}
              className={`nav-item${item.active ? ' nav-item-active' : ''}`}
            >
              <span className="nav-icon">{item.icon}</span>
              <span className="nav-label">{item.label}</span>
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" />
          <span>All systems live</span>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-left">
            <div className="tabs">
              <button
                type="button"
                className={`tab-btn${activeTab === 'chat' ? ' tab-btn-active' : ''}`}
                onClick={() => setActiveTab('chat')}
              >
                Audience Intelligence Chat
              </button>
              <button
                type="button"
                className={`tab-btn${activeTab === 'planner' ? ' tab-btn-active' : ''}`}
                onClick={() => setActiveTab('planner')}
              >
                Pre-Flight Planner
              </button>
            </div>
            <p className="topbar-subtitle">
              {activeTab === 'chat'
                ? 'Powered by Ollama + REST Countries API'
                : 'Generate a data-driven market entry strategy'}
            </p>
          </div>
          <span className="model-badge">llama3.2</span>
        </header>

        <div className="metrics">
          {metricCards.map((card) => (
            <div key={card.label} className="metric-card">
              <div className="metric-label">{card.label}</div>
              <div className="metric-value">{card.value}</div>
              <div className={`metric-sub ${card.subClass}`}>{card.sub}</div>
            </div>
          ))}
        </div>

        {activeTab === 'chat' ? (
          <>
            <div className="chat-area">
              {messages.map((msg, index) => (
                <div
                  key={index}
                  className={`message-row${msg.role === 'user' ? ' message-row-user' : ''}`}
                >
                  <div className={`avatar${msg.role === 'user' ? ' avatar-user' : ' avatar-ai'}`}>
                    {msg.role === 'user' ? 'T' : 'AI'}
                  </div>
                  <div className={`bubble${msg.role === 'user' ? ' bubble-user' : ' bubble-ai'}`}>
                    {msg.role === 'ai' && (
                      <div className="bubble-label">Global Audience Agent</div>
                    )}
                    {msg.role === 'ai' ? renderAIText(msg.text) : <p>{msg.text}</p>}
                  </div>
                </div>
              ))}

              {loading && (
                <div className="message-row">
                  <div className="avatar avatar-ai">AI</div>
                  <div className="bubble bubble-ai thinking-bubble">
                    <div className="bubble-label">Global Audience Agent</div>
                    <div className="thinking-dots">
                      <span className="dot" />
                      <span className="dot" />
                      <span className="dot" />
                    </div>
                  </div>
                </div>
              )}

              <div ref={chatEndRef} />
            </div>

            <div className="suggestions">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  className="suggestion-btn"
                  onClick={() => sendMessage(suggestion)}
                  disabled={loading}
                >
                  {suggestion}
                </button>
              ))}
            </div>

            <form className="input-bar" onSubmit={handleSubmit}>
              <input
                type="text"
                className="chat-input"
                placeholder="Ask about global markets and audience reach..."
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={loading}
              />
              <button
                type="submit"
                className="send-btn"
                disabled={loading || !input.trim()}
              >
                <IconSend size={16} stroke={2} />
                Send
              </button>
            </form>
          </>
        ) : (
          <PreFlightPlanner />
        )}
      </div>
    </div>
  );
}

export default App;
