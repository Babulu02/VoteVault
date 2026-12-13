import React from "react";

export interface TableProps {
  headers: string[];
  rows: React.ReactNode[][];
  emptyText?: string;
  zebra?: boolean;
}

export function Table({ headers, rows, emptyText = "-", zebra = false }: TableProps) {
  return (
    <div className="vv-table-wrap">
      <table className={`vv-table ${zebra ? "vv-table--zebra" : ""}`}>
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={headers.length} style={{ color: "var(--text-muted)" }}>
                {emptyText}
              </td>
            </tr>
          ) : (
            rows.map((row, rIdx) => (
              <tr key={rIdx}>
                {row.map((cell, cIdx) => (
                  <td key={cIdx} data-label={headers[cIdx]}>
                    {cell}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
