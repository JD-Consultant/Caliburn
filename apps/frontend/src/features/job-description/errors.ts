import { validateJobDescriptionErrorResponse } from '../../shared/api/generated/validators';
import { HttpError } from '../../shared/api/http';

export function requiresWriteVerification(error: unknown): boolean {
  return !(
    error instanceof HttpError &&
    validateJobDescriptionErrorResponse(error.body) &&
    error.body.detail.commit_status === 'not_committed'
  );
}
