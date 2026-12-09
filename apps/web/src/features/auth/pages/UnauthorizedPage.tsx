import { ArrowLeft, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";

export function UnauthorizedPage() {
  const { user } = useAuth();

  return (
    <div className="py-10 flex justify-center">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldAlert className="h-5 w-5 text-[#EF4444]" />
              Access Denied
            </CardTitle>
            <Badge variant="danger">403 Forbidden</Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-[#A1A9B8] leading-relaxed">
            Your current role (
            <span className="font-mono text-white">{user?.role ?? "Guest"}</span>)
            does not have permission to access this area. Authorization is enforced
            strictly by the backend API.
          </p>
          <Link to="/">
            <Button
              variant="secondary"
              size="md"
              leftIcon={<ArrowLeft className="h-4 w-4" />}
            >
              Return to Overview
            </Button>
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
