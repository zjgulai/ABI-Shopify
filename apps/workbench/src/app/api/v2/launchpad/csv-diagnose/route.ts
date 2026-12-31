import { NextResponse } from "next/server";
import { resolveRequestStoreContext } from "@/server/packLoader";
import {
  handleRouteError,
  optionalBoolean,
  optionalTrimmedString,
  parseJsonObjectBody,
} from "@/server/routeHelpers";
import { submitCsvDiagnose } from "@/server/wave10ProxyClient";

export const dynamic = "force-dynamic";

export async function POST(request: Request): Promise<NextResponse> {
  try {
    const ctx = resolveRequestStoreContext(request.headers);
    const raw = await parseJsonObjectBody(request, { allowEmpty: true });
    const useSample = optionalBoolean(raw, "use_sample");
    const ordersCsv = optionalTrimmedString(raw, "orders_csv");
    const productsCsv = optionalTrimmedString(raw, "products_csv");
    const adsCsv = optionalTrimmedString(raw, "ads_csv");
    const reviewsCsv = optionalTrimmedString(raw, "reviews_csv");
    const brandId = optionalTrimmedString(raw, "brand_id");

    const data = await submitCsvDiagnose(
      {
        use_sample: useSample,
        orders_csv: ordersCsv,
        products_csv: productsCsv,
        ads_csv: adsCsv,
        reviews_csv: reviewsCsv,
        brand_id: brandId,
      },
      ctx,
    );
    return NextResponse.json(data, { status: 200 });
  } catch (error) {
    return handleRouteError(error);
  }
}
