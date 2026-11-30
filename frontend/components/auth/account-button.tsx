'use client';

import { useEffect, useState } from 'react';
import { SignOut } from '@phosphor-icons/react';
import { Button } from '@/components/ui/button';
import { fetchMe, logout, type AccountUser } from '@/lib/api/auth';

/** Who is logged in, and a Log out button. */
export function AccountButton() {
  const [user, setUser] = useState<AccountUser | null>(null);

  useEffect(() => {
    fetchMe()
      .then((me) => setUser(me.user))
      .catch(() => setUser(null));
  }, []);

  const signOut = async () => {
    await logout().catch(() => undefined);
    window.location.assign('/login');
  };

  return (
    <div className="flex items-center gap-3">
      {user && (
        <span className="hidden font-mono text-xs uppercase tracking-wide text-ink-soft md:inline">
          {user.role === 'admin' ? 'Admin · ' : ''}
          {user.email}
        </span>
      )}
      <Button type="button" variant="ghost" size="sm" onClick={() => void signOut()}>
        <SignOut aria-hidden="true" />
        Log out
      </Button>
    </div>
  );
}
