import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import History from "./pages/History";
import ProblemList from "./pages/ProblemList";
import Practice from "./pages/Practice";
import Review from "./pages/Review";
import Stats from "./pages/Stats";

export default function App() {
  return (
    <BrowserRouter>
      <header className="site-header">
        <span className="hanko" aria-hidden="true">碁</span>
        <div className="wordmark">
          go-go
          <small>隅・辺の攻防トレーナー</small>
        </div>
        <nav className="site-nav">
          <Link to="/">問題一覧</Link>
          <Link to="/history">対局履歴</Link>
          <Link to="/stats">統計</Link>
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<ProblemList />} />
        <Route path="/practice/:sessionId" element={<Practice />} />
        <Route path="/review/:sessionId" element={<Review />} />
        <Route path="/history" element={<History />} />
        <Route path="/stats" element={<Stats />} />
      </Routes>
    </BrowserRouter>
  );
}
