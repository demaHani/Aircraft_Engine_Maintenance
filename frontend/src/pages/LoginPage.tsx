// The sign-in screen. On submit it calls POST /api/auth/login (the backend keeps the sign-in in an HttpOnly cookie) and
// passes the user to App, which opens that role's start page. Errors from the backend (wrong password, too many attempts,
// disabled account) are shown exactly as the backend returns them.

// The React state hook.
import { useState } from 'react';
// The icons: the logo, the show and hide password eyes, and the error icon.
import { Activity, Eye, EyeOff, AlertCircle } from 'lucide-react';
// The type of the signed-in user.
import type { User } from '../types';
// The API module used to sign in.
import { api } from '../api/endpoints';

// The input: a function that App calls with the signed-in user.
interface Props {
  onLogin: (user: User) => void; // called after a successful sign-in
}

// LoginPage signs in through the backend, then reports the user to App so its role-based view can be selected.
export default function LoginPage({ onLogin }: Props) {
  // The typed username.
  const [username, setUsername] = useState('');
  // The typed password.
  const [password, setPassword] = useState('');
  // Whether the password is shown in plain text.
  const [showPw, setShowPw] = useState(false);
  // The message of the last failed sign-in, or an empty text.
  const [error, setError] = useState(''); // show error -- if any
  // True while the sign-in request is running.
  const [loading, setLoading] = useState(false);

  // Runs when the form is submitted.
  const handleSubmit = async (e: React.FormEvent) => {
    // Stop the browser from reloading the page, which would lose the form.
    e.preventDefault(); // prevent refresh after submitting the form
    // Remove any old error message.
    setError(''); //delete the error message if any
    // Show the loading state on the button.
    setLoading(true); // and show the loading spinner
    // The sign-in may fail (wrong password, locked account), so it is inside a try block.
    try {
      // Send the username (without surrounding spaces) and the password; the answer is the signed-in user.
      const user = await api.login(username.trim(), password);
      // Tell App who signed in.
      onLogin(user);
    // If signing in fails, catch the error and show the message.
    } catch (err) {
      // Show the message from the backend, or a generic one.
      setError(err instanceof Error ? err.message : 'Sign-in failed. Try again.');
    // Whatever happens, stop the loading state.
    } finally {
      // Whatever happened, the loading state ends.
      setLoading(false);
    }
  };

  // The page: a centred card with the logo, the form, and the footer note.
  return (
    // The full-height page background.
    <div className="min-h-screen flex flex-col" style={{ backgroundColor: '#f5f7fa' }}>
      {/* The centred area. */}
      <div className="flex-1 flex flex-col items-center justify-center px-4 py-12">
        {/* The column width limit. */}
        <div className="w-full max-w-sm">
          {/* Header with the logo and the product name. */}
          <div className="text-center mb-8">
            {/* The square logo badge. */}
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-lg mb-4" style={{ backgroundColor: '#0b1f33' }}>
              {/* The activity icon. */}
              <Activity size={22} className="text-white" />
            {/* End of the heading block. */}
            </div>
            {/* The product name. */}
            <h1 className="text-2xl font-semibold text-slate-900 tracking-tight">AeroGuard</h1>
            {/* The subtitle. */}
            <p className="text-xs text-slate-500 mt-1 tracking-wide uppercase">Predictive Maintenance & Engine Health Platform</p>
          {/* End of the logo area. */}
          </div>

          {/* Form card */}
          <div className="bg-white border border-slate-200 rounded-lg shadow-sm px-6 py-7">
            {/* The form heading. */}
            <h2 className="text-sm font-semibold text-slate-700 mb-5">Sign In to AeroGuard</h2>

            {/* The error box, shown only when a sign-in failed. */}
            {error && (
              // The error box, shown only when there is an error.
              <div className="flex items-start gap-2.5 p-3 rounded mb-4 text-xs text-red-700" style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca' }}>
                {/* The warning icon. */}
                <AlertCircle size={14} className="flex-shrink-0 mt-0.5" />
                {/* The message. */}
                <span>{error}</span>
              {/* End of the error box. */}
              </div>
            )}

            {/* The sign-in form; submitting it runs handleSubmit. */}
            <form onSubmit={handleSubmit} className="space-y-4">
              {/* The username field. */}
              <div className="space-y-1.5">
                {/* The username label. */}
                <label htmlFor="username" className="text-xs font-medium text-slate-600 uppercase tracking-wide">Username</label>
                {/* The username input, required, with the browser's autocomplete for usernames. */}
                <input
                  // The username field's identifier, type and value.
                  id="username"
                  // The field type is plain text.
                  type="text"
                  // The field's current value.
                  value={username}
                  // Update the username as the person types.
                  onChange={e => setUsername(e.target.value)}
                  // Suggest the browser's saved username.
                  autoComplete="username"
                  // The hint shown inside the empty field.
                  placeholder="Enter your username"
                  // The username is required.
                  required
                  // The field's style, including the focus ring.
                  className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
                // End of the username field.
                />
              {/* End of the password field's container. */}
              </div>
              {/* The password field. */}
              <div className="space-y-1.5">
                {/* The password label. */}
                <label htmlFor="password" className="text-xs font-medium text-slate-600 uppercase tracking-wide">Password</label>
                {/* The wrapper that places the show button inside the input. */}
                <div className="relative">
                  {/* The password input; its type switches between hidden and visible. */}
                  <input
                    // The password field's identifier, and whether it is shown as text.
                    id="password"
                    // Show the password as text while the eye button is pressed.
                    type={showPw ? 'text' : 'password'}
                    // The field's current value.
                    value={password}
                    // Update the password as the person types.
                    onChange={e => setPassword(e.target.value)}
                    // Suggest the browser's saved password.
                    autoComplete="current-password"
                    // The hint shown inside the empty field.
                    placeholder="Enter your password"
                    // The password is required.
                    required
                    // The field's style, with room for the eye button.
                    className="w-full border border-slate-200 rounded px-3 py-2 pr-9 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
                  // End of the password field.
                  />
                  {/* The button that shows or hides the password. */}
                  <button
                    // The button type: it does not submit the form.
                    type="button"
                    // Show or hide the password when clicked.
                    onClick={() => setShowPw(v => !v)}
                    // The button's position and hover style.
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors"
                  // End of the eye button's attributes.
                  >
                    {/* The eye icon: crossed when the password is shown. */}
                    {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                  {/* End of the eye button. */}
                  </button>
                {/* End of the password input area. */}
                </div>
              {/* End of the password field block. */}
              </div>

              {/* The submit button; it shows a spinner while signing in. */}
              <button
                // The submit button's type, which sends the form.
                type="submit"
                // Disable the button while the sign-in request runs.
                disabled={loading}
                // The button's layout, and its colour, which changes while loading.
                className="w-full py-2.5 text-sm font-semibold text-white rounded transition-all disabled:opacity-70"
                // The button's colour: lighter blue while loading.
                style={{ backgroundColor: loading ? '#3b5fc0' : '#1d4ed8' }}
              // End of the submit button's attributes.
              >
                {/* Show a spinner and the word Authenticating while loading. */}
                {loading ? (
                  // The spinner and the "Authenticating" label.
                  <span className="flex items-center justify-center gap-2">
                    {/* The spinning ring drawn as SVG. */}
                    <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
                      {/* The faint ring. */}
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      {/* The brighter arc. */}
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                    {/* End of the spinner icon. */}
                    </svg>
                    {/* The word shown while the request runs. */}
                    Authenticating…
                  {/* End of the loading label. */}
                  </span>
                // Otherwise show the label Sign In.
                ) : 'Sign In'}
              {/* End of the submit button. */}
              </button>
            {/* End of the sign-in form. */}
            </form>
          {/* End of the sign-in card. */}
          </div>

          {/* The footer note. */}
          <p className="text-center text-[10px] text-slate-400 mt-5">
            {/* The disclaimer text. */}
            AeroGuard is a research/prototype decision-support system.<br />
            {/* The second line of the disclaimer. */}
            Not for operational use.
          {/* End of the disclaimer. */}
          </p>
        {/* End of the card footer. */}
        </div>
      {/* End of the login panel. */}
      </div>
    {/* End of the login page. */}
    </div>
  );
}
