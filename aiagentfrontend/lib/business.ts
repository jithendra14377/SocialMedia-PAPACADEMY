// Business types for the businesses the Super Admin gives each admin (the same list as aiagentbackend/business.py)
export const BUSINESS_TYPES: { key: string; label: string }[] = [
  { key: "real_estate", label: "Real estate" }, { key: "food", label: "Food & restaurant" }, { key: "education", label: "Education" },
  { key: "fashion", label: "Fashion & beauty" }, { key: "fitness", label: "Fitness & health" }, { key: "tech", label: "Technology & IT" },
  { key: "travel", label: "Travel & tourism" }, { key: "product", label: "Shop & products" }, { key: "events", label: "Events & weddings" },
  { key: "jobs", label: "Jobs & recruitment" }, { key: "other", label: "Other" },
];
export const businessLabel = (k: string | null | undefined) => BUSINESS_TYPES.find((t) => t.key === k)?.label ?? (k ? k.replace(/_/g, " ") : "");
