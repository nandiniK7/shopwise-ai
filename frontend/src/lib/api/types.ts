/** Friendly aliases for the generated OpenAPI types (src/types/api.generated.ts). */
import type { components } from "@/types/api.generated";

type Schemas = components["schemas"];

export type RegisterRequest = Schemas["RegisterRequest"];
export type LoginRequest = Schemas["LoginRequest"];
export type TokenResponse = Schemas["TokenResponse"];
export type UserSummary = Schemas["UserSummary"];
export type UserResponse = Schemas["UserResponse"];

export type ShoppingList = Schemas["ListOut"];
export type ShoppingListDetail = Schemas["ListDetailOut"];
export type ShoppingListItem = Schemas["ItemOut"];
export type ListCreate = Schemas["ListCreate"];
export type ListUpdate = Schemas["ListUpdate"];
export type ItemCreate = Schemas["ItemCreate"];
export type ItemUpdate = Schemas["ItemUpdate"];
export type BulkCreate = Schemas["BulkCreate"];
export type BulkItem = Schemas["BulkItem"];
export type ParseResponse = Schemas["ParseResponse"];
export type ParsedItem = Schemas["ParsedItemOut"];
export type Page<T> = { items: T[]; total: number; limit: number; offset: number };
export type OcrExtraction = Schemas["OcrExtractionOut"];
export type OcrExtractionSummary = Schemas["OcrExtractionSummaryOut"];
export type OcrSuggestion = Schemas["OcrSuggestionOut"];

export type Product = Schemas["ProductOut"];
export type ProductDetail = Schemas["ProductDetailOut"];
export type ProductPage = Schemas["ProductPage"];
export type Offer = Schemas["OfferOut"];
export type CategoryNode = Schemas["CategoryNode"];
export type Provider = Schemas["ProviderOut"];
export type ProductMatch = Schemas["ProductMatchOut"];
export type ItemMatches = Schemas["ItemMatchesOut"];
export type ListMatches = Schemas["ListMatchesOut"];
export type SelectedOffer = Schemas["SelectedOfferOut"];
export type ProductSort = "relevance" | "price_asc" | "unit_price_asc" | "name";

export type ListComparison = Schemas["ListComparisonOut"];
export type ItemComparison = Schemas["ItemComparisonOut"];
export type ComparisonOption = Schemas["OptionOut"];
export type Basket = Schemas["BasketOut"];
export type BasketLine = Schemas["BasketLineOut"];
export type MissingItem = Schemas["MissingItemOut"];
export type Budget = Schemas["BudgetOut"];
