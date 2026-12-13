import React, { useState } from 'react';
import './assistant.css';

// The wide version of the page now in the frame; the assistant has only the phone shape, so it gets no link.
function wideUrl({ pathname, search, hash }) {
  const query = new URLSearchParams(search);
  query.delete('phone');
  if (pathname.startsWith('/shop')) query.set('wide', '1');
  else if (!pathname.startsWith('/admin')) return null;
  return `${pathname}${query.size ? `?${query}` : ''}${hash}`;
}

// On a wide window a page is shown as it looks on a phone: the page itself, in a phone-sized frame.
export default function Phone() {
  const [wide, setWide] = useState(() => wideUrl(location));
  return (
    <div className="phone-stage">
      <iframe className="phone" title="Phone preview" src={location.pathname + location.search + location.hash}
        onLoad={(e) => setWide(wideUrl(e.target.contentWindow.location))} />
      {wide && <a className="phone-wide" href={wide}>View full screen</a>}
    </div>
  );
}
