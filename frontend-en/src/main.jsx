import React from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';
import Customer from './Customer.jsx';
import Assistant, { Shop } from './Assistant.jsx';
import Phone from './Phone.jsx';
import Admin from './Admin.jsx';
import { startFresh } from './fresh.js';

startFresh();

const isAdminPage = location.pathname.startsWith('/admin');
const isShop = location.pathname.startsWith('/shop');
// Inside the frame the window is phone-sized, so the page draws its own phone layout.
// The shopping screen is framed unless asked wide. The admin console is for a wide screen only.
const query = new URLSearchParams(location.search);
const framed = window.self === window.top && window.matchMedia('(min-width: 861px)').matches
  && isShop && !query.has('wide');
createRoot(document.getElementById('root')).render(framed ? <Phone /> : isAdminPage ? <Admin /> : isShop ? <Shop /> : <Assistant />);
