/**
 * 코스 서비스(course) API 함수 — 부모님 앱이 부르는 창구 + 정적 묶음 파일(G-1).
 * 함수 이름은 설계서 operationId 그대로. 결과는 응답 본문(res.data)
 * 계약: docs/design/api/course-service-api.yaml · 타입: src/types/generated/course.ts
 */
import axios from 'axios'
import type { components } from '@/types/generated/course'
import { courseApi } from './client'
import { BUNDLE_DOWNLOAD_TIMEOUT_MS, MAIN_RECOMMENDATION_TIMEOUT_MS, getBundleBaseUrl } from './config'

type S = components['schemas']

export type RecommendationResponse = S['RecommendationResponse']
export type RecommendationCard = S['RecommendationCard']
export type WeatherNotice = S['WeatherNotice']
export type WeatherBand = S['WeatherBand']
export type WarningType = S['WarningType']
export type SavedCourseListResponse = S['SavedCourseListResponse']
export type SavedCourseItem = S['SavedCourseItem']
export type CourseDetailResponse = S['CourseDetailResponse']
export type CourseSummary = S['CourseSummary']
export type MeasuredNumber = S['MeasuredNumber']
export type SlopeLevel = S['SlopeLevel']
export type ShelterItem = S['ShelterItem']
export type ShelterType = S['ShelterType']
export type ControlNotice = S['ControlNotice']
export type ControlStatus = S['ControlStatus']
export type DataAttribution = S['DataAttribution']
export type PassFeatureGuide = S['PassFeatureGuide']
export type SaveCourseResponse = S['SaveCourseResponse']
export type PassInterestResponse = S['PassInterestResponse']
export type ShelterReportRequest = S['ShelterReportRequest']
export type ShelterReportResponse = S['ShelterReportResponse']
export type BundleManifest = S['BundleManifest']
export type BundleFileRef = S['BundleFileRef']
export type CourseBundleRef = S['CourseBundleRef']
export type CourseBundle = S['CourseBundle']
export type CourseBundleShelter = S['CourseBundleShelter']
export type CourseBundleSegment = S['CourseBundleSegment']
export type SunsetEntry = S['SunsetEntry']
export type ConfigBundle = S['ConfigBundle']
export type RegionOption = S['RegionOption']
export type WalkPolicy = S['WalkPolicy']
export type SurveyQuestion = S['SurveyQuestion']

const enc = encodeURIComponent

/** 메인 추천 카드. 3초 안에 못 받으면 화면이 기본 추천 안내로 바꿈 */
export const getMainRecommendations = () =>
  courseApi
    .get<RecommendationResponse>('/courses/recommendations', { timeout: MAIN_RECOMMENDATION_TIMEOUT_MS })
    .then((r) => r.data)

export const getSavedCourses = () => courseApi.get<SavedCourseListResponse>('/courses/saved').then((r) => r.data)

export const recordPassInterest = (featureCode: string) =>
  courseApi.post<PassInterestResponse>('/courses/interests', { feature_code: featureCode }).then((r) => r.data)

export const getCourseDetail = (courseId: string) =>
  courseApi.get<CourseDetailResponse>(`/courses/${enc(courseId)}`).then((r) => r.data)

/** 다음에 갈 길로 담기(PUT 멱등, 같은 코스면 날짜만 바뀜). 날짜는 YYYY-MM-DD 또는 null */
export const saveCourse = (courseId: string, plannedDate: string | null) =>
  courseApi.put<SaveCourseResponse>(`/courses/${enc(courseId)}/saved`, { planned_date: plannedDate }).then((r) => r.data)

/** 쉼터 현장 제보(잠겼어요 · 없어졌어요). report_id는 휴대폰이 만든 멱등 키 */
export const reportShelter = (courseId: string, shelterId: string, body: ShelterReportRequest) =>
  courseApi
    .post<ShelterReportResponse>(`/courses/${enc(courseId)}/shelters/${enc(shelterId)}/reports`, body)
    .then((r) => r.data)

/* ───────── 정적 묶음 파일(G-1). 인증 없음, 주소는 runtime-env.js CDN_BASE ───────── */

const bundleApi = axios.create({ baseURL: getBundleBaseUrl(), timeout: BUNDLE_DOWNLOAD_TIMEOUT_MS })

/** 묶음 목록(판 번호 · sha256 · 크기) */
export const getBundleManifest = (signal?: AbortSignal) =>
  bundleApi.get<BundleManifest>('/bundles/manifest.json', { signal, headers: { 'Cache-Control': 'no-cache' } }).then((r) => r.data)

/**
 * 묶음 파일을 날 바이트로 받음(sha256 검증용). 목록의 path(기준 주소에서의 상대 경로)를 그대로 씀.
 * getCourseBundle · getConfigBundle 경로 모두 이 함수로 받음
 */
export const downloadBundleFile = (
  path: string,
  onProgress?: (loaded: number, total: number | undefined) => void,
  signal?: AbortSignal,
) =>
  bundleApi
    .get<ArrayBuffer>(`/${path.replace(/^\/+/, '')}`, {
      responseType: 'arraybuffer',
      signal,
      onDownloadProgress: (e) => onProgress?.(e.loaded, e.total),
    })
    .then((r) => r.data)

/** 코스 묶음 vN(getCourseBundle) */
export const getCourseBundle = (courseId: string, bundleVersion: number) =>
  bundleApi.get<CourseBundle>(`/bundles/courses/${enc(courseId)}/${bundleVersion}.json`).then((r) => r.data)

/** 설정 묶음 vN(getConfigBundle) */
export const getConfigBundle = (configVersion: number) =>
  bundleApi.get<ConfigBundle>(`/bundles/config/${configVersion}.json`).then((r) => r.data)
