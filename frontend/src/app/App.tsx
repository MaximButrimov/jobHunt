import { CandidateProfileView } from "../features/candidate-profiles/CandidateProfileView";
import { ApiStatus } from "./ApiStatus";

export function App() {
  return (
    <div className="app">
      <header className="app__header">
        <h1>Job Search Assistant</h1>
      </header>
      <main className="app__main">
        <p>Your data stays on this computer. Search and tracking are coming soon.</p>
        <ApiStatus />
        <CandidateProfileView />
      </main>
    </div>
  );
}
