"use client";
import { PageHeader } from "@/components/admin/kit";
import { ReportCenter } from "@/components/ReportCenter";

export default function SuperReports() {
  return (
    <div className="space-y-4 pb-4">
      <PageHeader title="Daily Reports" subtitle="Every post of every admin and user, for any day, as an Excel file." />
      <ReportCenter />
    </div>
  );
}
