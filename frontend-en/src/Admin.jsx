import React, { useState } from 'react';
import { streamRun } from './api.js';
import { Overview, Traces, ScenarioLab } from './Traces.jsx';
import Users from './Users.jsx';
import Data from './Data.jsx';

const TABS = [['overview', 'Overview'], ['traces', 'Execution Traces'], ['lab', 'Scenario Lab'], ['data', 'Data & Evaluation'], ['users', 'Users & Personas']];
export default function Admin() {
  // The customer screen links to "#orchestration".
  const hash = location.hash.slice(1) === 'orchestration' ? 'traces' : location.hash.slice(1);
  const [tab, setTab] = useState(TABS.some(([k]) => k === hash) ? hash : 'overview');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [labUser, setLabUser] = useState('mikyung');
  const open = (key) => { setTab(key); history.replaceState(null, '', `#${key}`); };

  // A run started here is selected as soon as it has an id.
  async function onRun(url, body, stay) {
    setBusy(true); setError(''); if (!stay) open('traces');
    try { await streamRun(url, body, (e) => { if (e.runId) setSelected(e.runId); }); } catch (e) { setError(e.message); }
    setBusy(false);
  }
  const show = (id) => { setSelected(id); open('traces'); };

  return (
    <div className="admin-app">
      <header className="top admin"><span className="logo">HistoryCart Admin Console</span><a href="/">Customer App</a></header>
      <nav className="tabs">{TABS.map(([key, name]) => (
        <button key={key} ref={(el) => { if (tab === key) el?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }} className={tab === key ? 'on' : ''} onClick={() => open(key)}>{name}</button>
      ))}</nav>
      <main>
        {error && <p className="up">{error}</p>}
        {tab === 'overview' && <Overview onShow={show} />}
        {tab === 'traces' && <Traces live={busy} onRun={onRun} selected={selected} onSelect={setSelected} />}
        {tab === 'lab' && <ScenarioLab busy={busy} onRun={onRun} onShow={show} userId={labUser} onUser={setLabUser} />}
        {tab === 'data' && <Data />}
        {tab === 'users' && <Users onShow={show} onLab={(id) => { setLabUser(id); open('lab'); }} />}
      </main>
    </div>
  );
}
