import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Logo, Spinner } from "./components/ui";
import HowItWorks from "./pages/HowItWorks";
import DemoHome from "./pages/DemoHome";
import Lab from "./pages/Lab";
import Login from "./pages/Login";
import OperatorConsole from "./pages/OperatorConsole";
import OperatorHome from "./pages/OperatorHome";
import PassengerHome from "./pages/PassengerHome";
import StationBoard from "./pages/StationBoard";
import TrainView from "./pages/TrainView";
import Evidence from "./pages/Evidence";
import { FogLab, JudgeMode } from "./pages/FogLab";
import { Alerts, FogHome, FogPlan, SharedJourney } from "./pages/FogPages";
import JourneyPage from "./pages/JourneyPage";

function Preparing({ error }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-rail px-6 text-center text-white">
      <Logo className="h-14 w-14" />
      {error ? (
        <>
          <p className="max-w-sm text-lg font-semibold">We couldn't start your demo.</p>
          <p className="max-w-sm text-white/75">{error.message} Please check your connection and reload the page.</p>
        </>
      ) : (
        <>
          <Spinner className="h-6 w-6 text-board" />
          <p className="max-w-sm text-white/85">Preparing your private demo: five trains, their timetables and past journeys…</p>
        </>
      )}
    </div>
  );
}

// The app opens on the login page. Everything else needs a choice there: an account, or "continue as
// a passenger without an account". Operator pages also need the OPERATOR or ADMIN role.
function Entered({ children, operator = false }) {
  const { entered, isOperator, sandbox, sandboxError } = useAuth();
  const location = useLocation();
  if (!entered) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (operator && !isOperator) return <Navigate to="/" replace />;
  if (!sandbox) return <Preparing error={sandboxError} />;
  return children;
}

// /join/ABC123 opens someone's demo on this device (e.g. the operator on a laptop, the passenger on a phone).
function Join() {
  const { code } = useParams();
  const { joinDemo, entered } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState(null);
  useEffect(() => {
    joinDemo(code).then(() => navigate(entered ? "/" : "/login", { replace: true })).catch(setError);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code]);
  return <Preparing error={error} />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/join/:code" element={<Join />} />
          <Route path="/" element={<Entered><PassengerHome /></Entered>} />
          <Route path="/train/:id" element={<Entered><TrainView /></Entered>} />
          <Route path="/station/:code" element={<Entered><StationBoard /></Entered>} />
          <Route path="/lab" element={<Entered><Lab /></Entered>} />
          <Route path="/how" element={<Entered><HowItWorks /></Entered>} />
          <Route path="/operator" element={<Entered operator><OperatorHome /></Entered>} />
          <Route path="/operator/run/:id" element={<Entered operator><OperatorConsole key="crew" /></Entered>} />
          <Route path="/demo" element={<Entered><DemoHome /></Entered>} />
          <Route path="/demo/run/:id" element={<Entered operator><OperatorConsole key="demo" demo /></Entered>} />
          <Route path="/fog" element={<Entered><FogHome /></Entered>} />
          <Route path="/fog/plan" element={<Entered><FogPlan /></Entered>} />
          <Route path="/fog/lab" element={<Entered><FogLab /></Entered>} />
          <Route path="/fog/judge" element={<Entered><JudgeMode /></Entered>} />
          <Route path="/fog/evidence" element={<Entered><Evidence /></Entered>} />
          <Route path="/journeys/:id" element={<Entered><JourneyPage /></Entered>} />
          <Route path="/alerts" element={<Entered><Alerts /></Entered>} />
          <Route path="/s/:token" element={<SharedJourney />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
