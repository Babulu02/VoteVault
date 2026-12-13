import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card } from "../components/ui";

export default function AccessDeniedPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();

  return (
    <Card title={t("accessDeniedTitle")}>
      <Alert variant="error" style={{ marginBottom: "var(--space-4)" }}>
        {t("accessDeniedMessage")}
      </Alert>
      <Button onClick={() => navigate("/")}>{t("backToHome")}</Button>
    </Card>
  );
}
