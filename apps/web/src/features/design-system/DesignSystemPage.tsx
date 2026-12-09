import { motion } from "framer-motion";
import { Check, Search, Sparkles, Terminal } from "lucide-react";
import { useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
  Table,
  type TableColumn,
} from "@/components/ui";

interface DesignTokenRow {
  token: string;
  value: string;
  usage: string;
}

const tokenRows: DesignTokenRow[] = [
  { token: "--color-bg-canvas", value: "#0B0C0E", usage: "Primary charcoal foundation" },
  { token: "--color-bg-surface", value: "#111317", usage: "Sidebar, tables, and elevated panels" },
  { token: "--color-accent", value: "#FF6B2C", usage: "Warm orange primary actions & focus" },
  { token: "--color-border-subtle", value: "#232730", usage: "Crisp hairline card & input borders" },
];

export function DesignSystemPage() {
  const [sampleInput, setSampleInput] = useState("support@resolveai.example");
  const [modalOpen, setModalOpen] = useState(false);

  const tokenColumns: TableColumn<DesignTokenRow>[] = [
    {
      key: "token",
      header: "Token",
      render: (row) => <span className="font-mono text-xs text-[#FF9A6C]">{row.token}</span>,
    },
    {
      key: "value",
      header: "Hex Value",
      render: (row) => (
        <span className="inline-flex items-center gap-2 font-mono text-xs text-[#E5E9F0]">
          <span
            className="h-3.5 w-3.5 rounded border border-white/15"
            style={{ backgroundColor: row.value }}
            aria-hidden="true"
          />
          {row.value}
        </span>
      ),
    },
    {
      key: "usage",
      header: "Semantic Role",
      render: (row) => <span className="text-xs text-[#9AA2B1]">{row.usage}</span>,
    },
  ];

  const inputError =
    sampleInput.trim().length > 0 && !sampleInput.includes("@")
      ? "Enter a valid workspace email address."
      : undefined;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <Badge variant="accent">UI System</Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            ResolveAI Enterprise Design System
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Accessible, keyboard-navigable UI primitives shared across all future stages.
          </p>
        </div>
        <Button
          variant="primary"
          size="md"
          leftIcon={<Sparkles className="h-4 w-4" />}
          onClick={() => setModalOpen(true)}
        >
          Open Modal Preview
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Buttons & Badges */}
        <Card>
          <CardHeader>
            <CardTitle>Buttons &amp; Status Badges</CardTitle>
            <CardDescription>
              Consistent sizing, loading indicators, and semantic contrast.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="flex flex-wrap items-center gap-2.5">
              <Button variant="primary">Primary Action</Button>
              <Button variant="secondary">Secondary</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="danger">Destructive</Button>
              <Button variant="primary" isLoading>
                Processing
              </Button>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#1E222B]">
              <Badge variant="neutral" dot>Neutral</Badge>
              <Badge variant="accent" dot>Accent</Badge>
              <Badge variant="success" dot>Healthy</Badge>
              <Badge variant="warning" dot>Degraded</Badge>
              <Badge variant="danger" dot>Blocked</Badge>
              <Badge variant="info" dot>Planned</Badge>
            </div>
          </CardContent>
        </Card>

        {/* Form Inputs */}
        <Card>
          <CardHeader>
            <CardTitle>Inputs &amp; Validation States</CardTitle>
            <CardDescription>
              Accessible labels, helper hints, and live validation feedback.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Input
              label="Workspace Notification Email"
              value={sampleInput}
              onChange={(e) => setSampleInput(e.target.value)}
              leftIcon={<Search className="h-4 w-4" />}
              error={inputError}
              hint="Try removing '@' to preview inline validation error styling."
            />
            <Input
              label="API Version Prefix"
              defaultValue="/api/v1"
              disabled
              leftIcon={<Terminal className="h-4 w-4" />}
              hint="Disabled state preserves legible contrast."
            />
          </CardContent>
          <CardFooter>
            <span className="text-xs text-[#7D8594]">WCAG AA contrast target</span>
            <Badge variant="success" className="gap-1">
              <Check className="h-3 w-3" /> Keyboard Ready
            </Badge>
          </CardFooter>
        </Card>
      </div>

      {/* Design Tokens Table */}
      <Card>
        <CardHeader>
          <CardTitle>Core Theme Palette</CardTitle>
          <CardDescription>
            Deep charcoal surface hierarchy paired with warm orange primary accents.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table
            columns={tokenColumns}
            data={tokenRows}
            rowKey={(row) => row.token}
          />
        </CardContent>
      </Card>

      {/* State Feedback Library */}
      <section className="space-y-4">
        <h2 className="text-base font-semibold text-white">
          Loading, Empty, Error &amp; Success States
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <LoadingState
            title="Loading voice session state"
            description="Standardized feedback while asynchronous queries resolve."
          />
          <EmptyState
            title="No active support sessions"
            description="Voice call history and autonomous resolution transcripts will appear here in Stage 2."
            action={<Button variant="secondary" size="sm">View Roadmap</Button>}
          />
        </div>
        <ErrorState
          title="Example recoverable error banner"
          message="Gracefully informs operators of transient failures with an actionable retry control."
          onRetry={() => {}}
        />
        <SuccessBanner
          title="Design system verified"
          message="All typography, surface tokens, and responsive grids are ready for Stage 2 feature modules."
        />
      </section>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Accessible Enterprise Modal"
        description="Supports Escape key dismissal, backdrop click, and Framer Motion transitions."
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={() => setModalOpen(false)}>
              Confirm
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-[#A1A9B8]">
          Modals in ResolveAI use consistent elevation, crisp hairline borders, and
          clear action hierarchy for operator confirmations and inspection drawers.
        </p>
      </Modal>
    </motion.div>
  );
}
