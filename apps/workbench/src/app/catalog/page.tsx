import { CatalogView } from "@/components/CatalogView";
import { fetchCatalogOverview } from "@/server/controlPlaneClient";

export const dynamic = "force-dynamic";

export default async function CatalogPage() {
  const catalog = await fetchCatalogOverview();
  return <CatalogView initialData={catalog} />;
}
