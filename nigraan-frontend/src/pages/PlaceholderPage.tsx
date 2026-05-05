import { LogOut, Construction } from 'lucide-react';
import { useAppDispatch, useAppSelector } from '../store';
import { logout } from '../store/authSlice';

interface Props {
  title: string;
  moduleId: string;
  description: string;
}

export default function PlaceholderPage({ title, moduleId, description }: Props) {
  const user = useAppSelector((s) => s.auth.user);
  const dispatch = useAppDispatch();

  return (
    <div className="min-h-full flex flex-col bg-background">
      <header className="flex items-center justify-between px-6 py-3 border-b border-border bg-card/40">
        <div className="flex items-center gap-3">
          <span className="font-semibold tracking-tight">{title}</span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-muted text-muted-foreground font-mono">
            {moduleId}
          </span>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="text-sm font-medium">{user?.full_name}</div>
            <div className="text-xs text-muted-foreground">{user?.role}</div>
          </div>
          <button
            onClick={() => dispatch(logout())}
            className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-accent"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </header>
      <main className="flex-1 flex items-center justify-center">
        <div className="text-center max-w-md px-6">
          <Construction className="h-10 w-10 mx-auto text-muted-foreground/60 mb-4" />
          <h2 className="text-lg font-semibold mb-2">{title}</h2>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
      </main>
    </div>
  );
}
