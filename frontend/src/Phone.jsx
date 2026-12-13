import React from 'react';
import './assistant.css';

// On a wide window a customer page is shown as it looks on a phone: the page itself, in a phone-sized frame.
export default function Phone() {
  return (
    <div className="phone-stage">
      <iframe className="phone" title="핸드폰 화면" src={location.pathname + location.search + location.hash} />
    </div>
  );
}
