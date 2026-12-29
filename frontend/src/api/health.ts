import { apiGet } from "./client";

// Shapes returned by backend/receivablesos/main.py.
export interface HealthResponse {
  status: string;
}

export interface DatabaseHealthResponse {
  status: string;
  database: string;
}

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/health");
}

export function getDatabaseHealth(): Promise<DatabaseHealthResponse> {
  return apiGet<DatabaseHealthResponse>("/health/db");
}
