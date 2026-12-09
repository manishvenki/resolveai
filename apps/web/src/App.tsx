import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { ModuleBoundaryPage } from "@/features/architecture/ModuleBoundaryPage";
import { DesignSystemPage } from "@/features/design-system/DesignSystemPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { EnvironmentPage } from "@/features/settings/EnvironmentPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AppShell>
            <Routes>
              <Route path="/" element={<OverviewPage />} />
              <Route path="/design-system" element={<DesignSystemPage />} />
              <Route path="/environment" element={<EnvironmentPage />} />
              <Route path="/modules/:moduleId" element={<ModuleBoundaryPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AppShell>
        </BrowserRouter>
      </QueryClientProvider>
    </MotionConfig>
  );
}

export default App;
