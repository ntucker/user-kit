import { useState } from 'react';

export interface Item {
  id: string;
  label: string;
}

export function List({ initialItems }: { initialItems: Item[] }) {
  const [items, setItems] = useState(initialItems);
  const [draft, setDraft] = useState('');

  function add() {
    if (!draft.trim()) return;
    setItems(prev => [...prev, { id: crypto.randomUUID(), label: draft.trim() }]);
    setDraft('');
  }

  function remove(id: string) {
    setItems(prev => prev.filter(item => item.id !== id));
  }

  return (
    <div className="list">
      <form
        onSubmit={e => {
          e.preventDefault();
          add();
        }}
      >
        <input value={draft} onChange={e => setDraft(e.target.value)} placeholder="New item" />
        <button type="submit">Add</button>
      </form>
      <ul>
        {items.map(item => (
          <li key={item.id}>
            {item.label}
            <button onClick={() => remove(item.id)} aria-label={`Remove ${item.label}`}>
              ×
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
