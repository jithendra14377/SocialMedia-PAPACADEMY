"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function Review() {
  const router = useRouter();
  useEffect(() => { router.replace("/admin/approvals"); }, [router]);
  return null;
}