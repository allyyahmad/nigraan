import { useState, useEffect } from "react";
import { useNavigate, Link } from "react-router-dom";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/contexts/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toast } from "sonner";
import logo from "@/assets/nigraan-logo.png";
import { ShieldCheck, Loader2 } from "lucide-react";

const Auth = () => {
  const nav = useNavigate();
  const { user, loading } = useAuth();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!loading && user) nav("/", { replace: true });
  }, [user, loading, nav]);

  const handleSignIn = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    const { error } = await supabase.auth.signInWithPassword({
      email: String(fd.get("email")),
      password: String(fd.get("password")),
    });
    setBusy(false);
    if (error) return toast.error(error.message);
    toast.success("Welcome back, operator.");
    nav("/", { replace: true });
  };

  const handleSignUp = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    const { error } = await supabase.auth.signUp({
      email: String(fd.get("email")),
      password: String(fd.get("password")),
      options: {
        emailRedirectTo: `${window.location.origin}/`,
        data: { full_name: String(fd.get("full_name")) },
      },
    });
    setBusy(false);
    if (error) return toast.error(error.message);
    toast.success("Account created. You can sign in now.");
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden bg-gradient-header p-10 text-primary-foreground lg:flex lg:flex-col">
        <div className="flex items-center gap-3">
          <img src={logo} alt="NIGRAAN" width={48} height={48} className="h-12 w-12" />
          <div>
            <p className="font-mono text-[11px] tracking-[0.25em] text-accent">GOVERNMENT OF PAKISTAN</p>
            <p className="text-2xl font-bold tracking-wider">NIGRAAN</p>
            <p className="text-xs text-primary-foreground/70">Surveillance Operations Centre</p>
          </div>
        </div>
        <div className="mt-auto space-y-4">
          <ShieldCheck className="h-10 w-10 text-accent" />
          <h2 className="text-3xl font-bold leading-tight">Secure Operator Access</h2>
          <p className="max-w-md text-sm text-primary-foreground/80">
            Restricted system. All sessions are logged and audited. Unauthorised access is prosecutable
            under the Prevention of Electronic Crimes Act.
          </p>
          <div className="flex items-center gap-2 font-mono text-[11px] tracking-widest text-primary-foreground/60">
            <span className="h-2 w-2 animate-blink rounded-full bg-success" /> SYSTEM ONLINE · AI ANALYSIS ACTIVE
          </div>
        </div>
      </div>

      <div className="flex items-center justify-center bg-background p-6">
        <div className="w-full max-w-sm">
          <div className="mb-6 lg:hidden">
            <img src={logo} alt="NIGRAAN" className="mx-auto h-14 w-14" />
            <h1 className="mt-2 text-center text-xl font-bold">NIGRAAN</h1>
          </div>
          <h1 className="mb-1 text-2xl font-bold">Operator Console</h1>
          <p className="mb-6 text-sm text-muted-foreground">Sign in with your authorised credentials.</p>

          <Tabs defaultValue="signin">
            <TabsList className="grid w-full grid-cols-2">
              <TabsTrigger value="signin">Sign in</TabsTrigger>
              <TabsTrigger value="signup">Request access</TabsTrigger>
            </TabsList>

            <TabsContent value="signin">
              <form onSubmit={handleSignIn} className="space-y-3">
                <div>
                  <Label htmlFor="si-email">Official email</Label>
                  <Input id="si-email" name="email" type="email" required autoComplete="email" />
                </div>
                <div>
                  <Label htmlFor="si-pw">Password</Label>
                  <Input id="si-pw" name="password" type="password" required autoComplete="current-password" />
                </div>
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : "Sign in"}
                </Button>
              </form>
            </TabsContent>

            <TabsContent value="signup">
              <form onSubmit={handleSignUp} className="space-y-3">
                <div>
                  <Label htmlFor="su-name">Full name</Label>
                  <Input id="su-name" name="full_name" required />
                </div>
                <div>
                  <Label htmlFor="su-email">Official email</Label>
                  <Input id="su-email" name="email" type="email" required autoComplete="email" />
                </div>
                <div>
                  <Label htmlFor="su-pw">Password</Label>
                  <Input id="su-pw" name="password" type="password" required minLength={8} autoComplete="new-password" />
                  <p className="mt-1 text-[11px] text-muted-foreground">Min 8 chars. Avoid leaked passwords.</p>
                </div>
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : "Create operator account"}
                </Button>
              </form>
            </TabsContent>
          </Tabs>

          <p className="mt-6 text-center font-mono text-[10px] tracking-widest text-muted-foreground">
            v1.0 · BUILD 2026.04 · <Link to="/" className="underline">RETURN TO CONSOLE</Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export default Auth;