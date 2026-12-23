import { capitalize } from "@/utils/string";

type ValidationErrorBody = {
  details?: {
    msg?: string;
    loc?: string;
  };
};

type ErrorBody = {
  message?: string;
  detail?: string;
};

export async function throwApiError(response: Response): Promise<never> {
  const body: ValidationErrorBody & ErrorBody = await response.json().catch(() => ({}));

  if (response.status === 422) {
    throw new Error(
      capitalize(`${body.details?.loc ?? ""}: ${body.details?.msg ?? ""}`),
    );
  }

  throw new Error(body.message ?? body.detail ?? "Unknown error");
}
