"use client";
// Daily Reports for a client admin: the posts and actions of the admin and their own users.
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loading, PageHeader } from "@/components/admin/kit";
import { ReportCenter } from "@/components/ReportCenter";
import { api } from "@/lib/api";

export default function AdminDailyReports() {
  const router = useRouter();
  const [ok, setOk] = useState(false);
  useEffect(() => { // the Super Admin has this page in the Super Admin portal, with every admin in it
    api<{ admin_role?: string }>("/auth/me")
      .then((u) => { if (u.admin_role === "superadmin") router.replace("/super/reports"); else setOk(true); })
      .catch(() => router.replace("/login"));
  }, [router]);
  if (!ok) return <Loading />;
  return (
    <div className="space-y-4 pb-4">
      <PageHeader title="Daily Reports" subtitle="What you and your users did on any day: every post and every action, as an Excel file." />
      <ReportCenter />
    </div>
  );
}
