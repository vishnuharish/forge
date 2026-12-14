import { Sparkles } from "lucide-react";

export default function App() {
  return (
    <main className="min-h-screen grid place-items-center bg-slate-50 text-slate-700">
      <div className="text-center space-y-3">
        <Sparkles className="mx-auto h-10 w-10 text-indigo-500" />
        <h1 className="text-2xl font-semibold">Your app will appear here</h1>
        <p className="text-sm text-slate-500">Describe what you want to build in the chat.</p>
      </div>
    </main>
  );
}
