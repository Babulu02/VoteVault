import { useState } from "react";
import { Mail, ShieldCheck, Smartphone, User } from "lucide-react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CopyField,
  EmptyState,
  Input,
  LanguageSwitcher,
  Modal,
  OtpInput,
  Select,
  Skeleton,
  Spinner,
  Stepper,
  Table,
  ThemeToggle,
  ToastStack,
} from "../components/ui";

export default function DesignSystemPage() {
  const [modalOpen, setModalOpen] = useState(false);
  const [otpVal, setOtpVal] = useState("123");
  const [selectVal, setSelectVal] = useState("en");

  return (
    <div>
      <Card
        title="VoteVault Design System (/design)"
        headerRight={
          <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
            <LanguageSwitcher />
            <ThemeToggle />
          </div>
        }
      >
        <p style={{ color: "var(--color-text-muted, var(--text-muted))", marginTop: 0 }}>
          Dev-only showcase of all reusable components, states, and light/dark tokens.
        </p>
      </Card>

      <Card title="Buttons">
        <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", alignItems: "center" }}>
          <Button variant="primary" size="sm">Primary SM</Button>
          <Button variant="primary" size="md">Primary MD</Button>
          <Button variant="primary" size="lg">Primary LG</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button loading>Loading</Button>
          <Button disabled>Disabled</Button>
        </div>
      </Card>

      <Card title="Inputs, Select & OTP Input">
        <div style={{ display: "grid", gap: "var(--space-4)", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))" }}>
          <Input label="Voter ID" prefixIcon={<User size={16} strokeWidth={1.75} />} helperText="Minimum 3 characters" placeholder="voter-001" />
          <Input label="Mobile (E.164)" prefixIcon={<Smartphone size={16} strokeWidth={1.75} />} error="Include country code (+91...)" defaultValue="9876543210" />
          <Select
            label="Language"
            value={selectVal}
            onChange={(e) => setSelectVal(e.target.value)}
            options={[
              { value: "en", label: "English" },
              { value: "te", label: "Telugu" },
              { value: "hi", label: "Hindi" },
            ]}
          />
        </div>
        <div style={{ marginTop: "var(--space-4)" }}>
          <OtpInput label="Email OTP" icon={<Mail size={16} strokeWidth={1.75} />} value={otpVal} onChange={setOtpVal} />
        </div>
      </Card>

      <Card title="Stepper, Badges, Alerts & CopyField">
        <Stepper
          steps={[
            { id: "1", label: "Identity" },
            { id: "2", label: "Verification" },
            { id: "3", label: "Ballot" },
          ]}
          activeIndex={1}
        />
        <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", marginBottom: "var(--space-4)" }}>
          <Badge variant="info">Enrolled</Badge>
          <Badge variant="success" icon={<ShieldCheck size={12} strokeWidth={1.75} />}>Verified</Badge>
          <Badge variant="warning">Fallback used</Badge>
          <Badge variant="success">Vote recorded</Badge>
          <Badge variant="danger">Error</Badge>
        </div>
        <div style={{ display: "grid", gap: "var(--space-2)", marginBottom: "var(--space-4)" }}>
          <Alert variant="info">Info alert message</Alert>
          <Alert variant="success">Success alert message</Alert>
          <Alert variant="warning">Warning alert message</Alert>
          <Alert variant="error">Error alert message</Alert>
        </div>
        <CopyField label="Receipt" value="0x5fbdb2315678afecb367f032d93f642f64180aa3" />
      </Card>

      <Card title="Table, Skeleton, EmptyState, Modal & Spinner">
        <Table
          zebra
          headers={["Voter", "Status", "Action"]}
          rows={[
            ["voter-001", <Badge key="1" variant="success">Verified</Badge>, "BALLOT_CAST"],
            ["voter-002", <Badge key="2" variant="warning">Fallback used</Badge>, "FALLBACK_OTP_USED"],
          ]}
        />
        <div style={{ display: "flex", gap: "var(--space-4)", alignItems: "center", marginTop: "var(--space-4)", flexWrap: "wrap" }}>
          <Spinner />
          <div style={{ width: 180 }}><Skeleton height={24} /></div>
          <Button variant="secondary" onClick={() => setModalOpen(true)}>Open Modal</Button>
        </div>
        <div style={{ marginTop: "var(--space-4)" }}>
          <EmptyState title="No active ballots" description="Elections will appear here once opened by the Electoral Authority." />
        </div>
        <Modal open={modalOpen} title="Confirm Choice" onClose={() => setModalOpen(false)}>
          <p>Review your selection before Paillier encryption.</p>
          <Button onClick={() => setModalOpen(false)}>Close</Button>
        </Modal>
        <ToastStack items={[]} />
      </Card>
    </div>
  );
}
