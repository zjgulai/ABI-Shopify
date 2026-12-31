import { CatalogView } from "@/components/CatalogView";
import { fetchCatalogOverview } from "@/server/controlPlaneClient";
import { resolveServerPageContext } from "@/server/packLoader";

export const dynamic = "force-dynamic";

export default async function CatalogPage() {
  const ctx = await resolveServerPageContext();
  const catalog = await fetchCatalogOverview(ctx);
  return <CatalogView initialData={catalog} />;
}
