// Boundary helpers: unknown in, typed values out. No component or route parses JSON on its own.
import fs from "node:fs";

export type Parsed<T> =
  | { status: "ok"; data: T }
  | { status: "missing" }
  | { status: "invalid"; reason: string };

export function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

export function str(r: Record<string, unknown>, key: string): string | null {
  const v = r[key];
  return typeof v === "string" && v.trim() !== "" ? v : null;
}

export function num(r: Record<string, unknown>, key: string): number | null {
  const v = r[key];
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export function bool(r: Record<string, unknown>, key: string): boolean | null {
  const v = r[key];
  return typeof v === "boolean" ? v : null;
}

export function strList(r: Record<string, unknown>, key: string): string[] | null {
  const v = r[key];
  if (!Array.isArray(v)) return null;
  const out: string[] = [];
  for (const item of v) {
    if (typeof item !== "string") return null;
    out.push(item);
  }
  return out;
}

export function rec(r: Record<string, unknown>, key: string): Record<string, unknown> | null {
  const v = r[key];
  return isRecord(v) ? v : null;
}

export function readText(abs: string): Parsed<string> {
  try {
    return { status: "ok", data: fs.readFileSync(abs, "utf8") };
  } catch (err) {
    if (isErrno(err, "ENOENT") || isErrno(err, "ENOTDIR")) return { status: "missing" };
    return { status: "invalid", reason: err instanceof Error ? err.message : "unreadable" };
  }
}

export function readJson(abs: string): Parsed<unknown> {
  const text = readText(abs);
  if (text.status !== "ok") return text;
  try {
    const value: unknown = JSON.parse(text.data.replace(/^﻿/, ""));
    return { status: "ok", data: value };
  } catch (err) {
    return { status: "invalid", reason: err instanceof Error ? err.message : "not JSON" };
  }
}

export function readJsonObject(abs: string): Parsed<Record<string, unknown>> {
  const raw = readJson(abs);
  if (raw.status !== "ok") return raw;
  if (!isRecord(raw.data)) return { status: "invalid", reason: "expected a JSON object" };
  return { status: "ok", data: raw.data };
}

export function isErrno(err: unknown, code: string): boolean {
  return isRecord(err) && err["code"] === code;
}

export function fileExists(abs: string): boolean {
  try {
    return fs.statSync(abs).isFile();
  } catch {
    return false;
  }
}
