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
};

export default workspacesService;
