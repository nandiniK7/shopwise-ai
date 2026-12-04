"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { addItemsBulk } from "@/lib/api/lists";
import {
  fetchExtraction,
  fetchExtractions,
  uploadForOcr,
  type UploadProgress,
} from "@/lib/api/ocr";
import { queryKeys } from "@/lib/api/query-keys";
import type { BulkItem } from "@/lib/api/types";

export function useExtractions(offset = 0, listId?: string) {
  return useQuery({
    queryKey: queryKeys.extractionsPage(offset, listId),
    queryFn: ({ signal }) => fetchExtractions(offset, listId, signal),
    placeholderData: (previous) => previous,
  });
}

export function useExtraction(extractionId: string | null) {
  return useQuery({
    queryKey: queryKeys.extraction(extractionId ?? "none"),
    queryFn: ({ signal }) => fetchExtraction(extractionId!, signal),
    enabled: extractionId !== null,
  });
}

export function useOcrUpload(listId: string | null, onProgress: (p: UploadProgress) => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => uploadForOcr(file, listId, { onProgress }),
    onSuccess: (extraction) => {
      queryClient.setQueryData(queryKeys.extraction(extraction.id), extraction);
      void queryClient.invalidateQueries({ queryKey: queryKeys.extractions });
    },
  });
}

/** Save confirmed OCR suggestions: source "ocr", linked to the extraction. */
export function useSaveOcrItems(listId: string, extractionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (items: BulkItem[]) =>
      addItemsBulk(listId, { source: "ocr", ocr_extraction_id: extractionId, items }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.lists });
      void queryClient.invalidateQueries({ queryKey: queryKeys.extractions });
    },
  });
}
