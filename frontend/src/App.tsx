import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import ProblemList from "./pages/ProblemList";
import Practice from "./pages/Practice";
import Review from "./pages/Review";
import Stats from "./pages/Stats";

export default function App() {
  return (
    <BrowserRouter>
      <nav>
        <Link to="/">問題一覧</Link> | <Link to="/stats">統計</Link>
      </nav>
      <Routes>
        <Route path="/" element={<ProblemList />} />
        <Route path="/practice/:sessionId" element={<Practice />} />
        <Route path="/review/:sessionId" element={<Review />} />
        <Route path="/stats" element={<Stats />} />
      </Routes>
    </BrowserRouter>
  );
}
