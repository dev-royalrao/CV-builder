import { Suspense } from 'react';
import { AuthForm } from '@/components/auth/auth-form';

export const metadata = { robots: { index: false, follow: false } };

export default function Page() {
  return (
    <Suspense>
      <AuthForm mode="admin" />
    </Suspense>
  );
}
