import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Mail, Lock, User, Loader2, ArrowRight, AlertCircle, GitGraph } from 'lucide-react';
import { useAuth } from '../contexts/authState';
import { googleAuthAvailable, googleAuthorizeUrl, rememberGoogleNext } from '../lib/googleAuth';
import { nextFrom, withNext } from '../lib/nextPath';
import AuthShell from './AuthShell';

export default function Signup() {
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
  });
  const [validationError, setValidationError] = useState<string | null>(null);
  const { register, isLoading, error, clearError } = useAuth();
  /** U4: the answer to signing up is the same for a free or a taken address. */
  const [sentMessage, setSentMessage] = useState<string | null>(null);
  /* The sign-in link keeps `?next=` (a public agent link sends people here
     with it), so they land on the page they came for after verifying. */
  const { search } = useLocation();
  // Where a Google sign-up and the "Log in" link should return to.
  const landing = nextFrom(search);

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setValidationError(null);

    // Validate passwords match
    if (formData.password !== formData.confirmPassword) {
      setValidationError('Passwords do not match.');
      return;
    }

    // Validate password strength (at least 8 characters)
    if (formData.password.length < 8) {
      setValidationError('Password must be at least 8 characters long.');
      return;
    }

    try {
      setSentMessage(await register(formData.email, formData.password, formData.name));
    } catch {
      // Error is handled by AuthContext
    }
  };

  const handleGoogleLogin = () => {
    // Kept in sessionStorage: Google's round trip drops the query string.
    rememberGoogleNext(landing);
    window.location.href = googleAuthorizeUrl();
  };

  const displayError = validationError || error;

  if (sentMessage) {
    return (
      <AuthShell>
        <div className="w-full max-w-sm space-y-4 animate-slide-up" role="status">
          <h1 className="text-2xl font-semibold">{sentMessage}</h1>
          <p className="text-sm text-muted-foreground">
            We sent a link to {formData.email}. Open it to verify your address, then sign in.
            The link works for 48 hours.
          </p>
          <Link to={`/login${search}`} className="inline-flex items-center gap-2 text-sm font-medium underline underline-offset-4">
            Go to sign in <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <div className="w-full max-w-sm space-y-6 animate-slide-up">
        <div>
          <div className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <GitGraph className="h-5 w-5" />
          </div>
          <h1 className="text-2xl font-semibold">Create an account</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Get started with your free workspace today.
          </p>
        </div>

        {displayError && (
          <div className="flex items-center gap-2 rounded-md border border-destructive/20 bg-destructive/10 p-3 text-destructive animate-scale-in">
            <AlertCircle className="h-4 w-4 flex-shrink-0" />
            <span className="text-sm">{displayError}</span>
          </div>
        )}

        {/* Google first on phones. Hidden where the built redirect URI does not
            match this origin — Google would reject it and strand the user on an
            error page. */}
        {googleAuthAvailable() && (
          <div className="space-y-4">
            <button
              type="button"
              onClick={handleGoogleLogin}
              className="inline-flex h-11 w-full items-center justify-center rounded-md border border-border bg-background px-4 text-sm font-medium transition-colors duration-150 hover:bg-secondary hover:text-foreground"
            >
              <svg className="mr-2 h-5 w-5" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                  fill="#4285F4"
                />
                <path
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                  fill="#34A853"
                />
                <path
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                  fill="#FBBC05"
                />
                <path
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                  fill="#EA4335"
                />
              </svg>
              Continue with Google
            </button>

            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              <span className="h-px flex-1 bg-border" aria-hidden="true" />
              or with email
              <span className="h-px flex-1 bg-border" aria-hidden="true" />
            </div>
          </div>
        )}

        <form onSubmit={handleSignup} className="space-y-4">
          <div className="space-y-2">
            <label className="text-sm font-medium leading-none" htmlFor="name">
              Full Name
            </label>
            <div className="relative">
              <User className="absolute left-3 top-2.5 h-5 w-5 text-muted-foreground" />
              <input
                id="name"
                type="text"
                placeholder="John Doe"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 pl-10 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50 focus-visible:border-primary/50 transition-colors duration-150"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium leading-none" htmlFor="email">
              Email
            </label>
            <div className="relative">
              <Mail className="absolute left-3 top-2.5 h-5 w-5 text-muted-foreground" />
              <input
                id="email"
                type="email"
                placeholder="name@example.com"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 pl-10 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50 focus-visible:border-primary/50 transition-colors duration-150"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium leading-none" htmlFor="password">
              Password
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-2.5 h-5 w-5 text-muted-foreground" />
              <input
                id="password"
                type="password"
                placeholder="At least 8 characters"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 pl-10 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50 focus-visible:border-primary/50 transition-colors duration-150"
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium leading-none" htmlFor="confirmPassword">
              Confirm Password
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-2.5 h-5 w-5 text-muted-foreground" />
              <input
                id="confirmPassword"
                type="password"
                placeholder="Re-enter your password"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 pl-10 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50 focus-visible:border-primary/50 transition-colors duration-150"
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                required
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="mt-4 inline-flex h-10 w-full items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground ring-offset-background transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50"
          >
            {isLoading ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Creating account...
              </>
            ) : (
              <>
                Create account
                <ArrowRight className="ml-2 h-4 w-4" />
              </>
            )}
          </button>
        </form>

        <div className="text-center text-xs text-muted-foreground">
          By clicking create account, you agree to our{' '}
          <Link to="/terms" className="underline transition-colors hover:text-primary">Terms of Service</Link>
          {' '}and{' '}
          <Link to="/privacy" className="underline transition-colors hover:text-primary">Privacy policy</Link>.
        </div>

        <p className="text-center text-sm text-muted-foreground">
          Already have an account?{' '}
          <Link to={search ? withNext('/login', landing) : '/login'} className="font-semibold text-primary transition-colors hover:text-primary/80">
            Sign in
          </Link>
        </p>
      </div>
    </AuthShell>
  );
}
