import { useTranslation } from "react-i18next";
import ChatWidget from "../components/ChatWidget";
import { Alert, Card } from "../components/ui";

export default function HelpPage() {
  const { t } = useTranslation();

  return (
    <>
      <Card title={t("helpPageTitle")}>
        <Alert variant="info" style={{ marginBottom: "var(--space-4)" }}>
          <strong>{t("votingInstructionsTitle")}:</strong> {t("votingInstructions")}
        </Alert>
        <ChatWidget embedded />
      </Card>
    </>
  );
}
