/**
 * Workspaces — the Code page's routes: is there an engine, and which GitHub
 * repos has this user cloned into their workspace.
 */
import apiClient from './client';
import type { components } from './generated';

export type CodeProject = components['schemas']['CodeProject'];
export type CodeProjectList = components['schemas']['CodeProjectList'];
export type CodeProjectCreate = components['schemas']['CodeProjectCreateRequest'];
export type WorkspaceCapabilities = components['schemas']['WorkspaceCapabilities'];
export type CodeFeatureSummary = components['schemas']['CodeFeatureSummary'];
export type CodeFeatureDetail = components['schemas']['CodeFeatureDetail'];
export type CodeFeatureList = components['schemas']['CodeFeatureList'];
export type CodeFeatureDiff = components['schemas']['CodeFeatureDiff'];

/** The server gives the clone 4 minutes and then still has work to do, so wait longer than that. */
export const CLONE_REQUEST_TIMEOUT_MS = 6 * 60 * 1000;

const workspacesService = {
  async capabilities(): Promise<WorkspaceCapabilities> {
    const { data } = await apiClient.get<WorkspaceCapabilities>('/workspaces/capabilities/');
    return data;
  },

  async listProjects(): Promise<CodeProjectList> {
    const { data } = await apiClient.get<CodeProjectList>('/workspaces/projects/');
    return data;
  },

  async createProject(input: CodeProjectCreate): Promise<CodeProject> {
    const { data } = await apiClient.post<CodeProject>('/workspaces/projects/', input, {
      timeout: CLONE_REQUEST_TIMEOUT_MS,
    });
    return data;
  },

  async listFeatures(projectId?: number): Promise<CodeFeatureList> {
    const query = projectId !== undefined ? `?project=${projectId}` : '';
    const { data } = await apiClient.get<CodeFeatureList>(`/workspaces/features/${query}`);
    return data;
  },

  async getFeature(id: number): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.get<CodeFeatureDetail>(`/workspaces/features/${id}/`);
    return data;
  },

  async createFeature(project: number, intent: string, title?: string): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>('/workspaces/features/', {
      project,
      intent,
      ...(title ? { title } : {}),
    });
    return data;
  },

  async approvePlan(id: number, commands?: Record<string, string>): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>(
      `/workspaces/features/${id}/approve-plan/`,
      commands ? { commands } : {},
    );
    return data;
  },

  async replanFeature(id: number, note: string): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>(
      `/workspaces/features/${id}/replan/`,
      { note },
    );
    return data;
  },

  async openPullRequest(id: number): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>(`/workspaces/features/${id}/open-pr/`);
    return data;
  },

  async cancelFeature(id: number): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>(`/workspaces/features/${id}/cancel/`);
    return data;
  },

  async retryFeature(id: number): Promise<CodeFeatureDetail> {
    const { data } = await apiClient.post<CodeFeatureDetail>(`/workspaces/features/${id}/retry/`);
    return data;
  },

  async featureDiff(id: number): Promise<CodeFeatureDiff> {
    const { data } = await apiClient.get<CodeFeatureDiff>(`/workspaces/features/${id}/diff/`);
    return data;
  },
};

export default workspacesService;
