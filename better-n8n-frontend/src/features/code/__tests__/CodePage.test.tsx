// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';

import CodePage from '..';
import workspacesService from '@/api/workspaces';

vi.mock('@/api/workspaces', () => ({
  default: { capabilities: vi.fn(), listProjects: vi.fn(), createProject: vi.fn() },
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const api = vi.mocked(workspacesService);

const project = (id: number, name: string) => ({
  id,
  name,
  repo_url: `https://github.com/octo/${name}`,
  default_branch: 'main',
  workspace_path: `/home/user/projects/${name}`,
});

const httpError = (status: number, data: unknown) =>
  Object.assign(new Error(`HTTP ${status}`), { response: { status, data } });

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <CodePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const urlInput = () => screen.getByLabelText('GitHub URL') as HTMLInputElement;
const nameInput = () => screen.getByLabelText(/Project name/) as HTMLInputElement;

async function submit(url: string, name = '') {
  fireEvent.change(await screen.findByLabelText('GitHub URL'), { target: { value: url } });
  fireEvent.change(nameInput(), { target: { value: name } });
  fireEvent.click(screen.getByRole('button', { name: 'Add project' }));
}

beforeEach(() => {
  api.capabilities.mockResolvedValue({ available: true, engine: 'docker' });
  api.listProjects.mockResolvedValue({ results: [], truncated: false });
});

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('Code page', () => {
  it('shows a loading state while the engine is being checked', () => {
    api.capabilities.mockReturnValue(new Promise(() => {}));
    renderPage();
    expect(screen.getByRole('status', { name: 'Loading' })).toBeTruthy();
    expect(screen.queryByLabelText('GitHub URL')).toBeNull();
  });

  it('offers Retry when the check fails', async () => {
    api.capabilities.mockRejectedValueOnce(new Error('down'));
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
    expect(await screen.findByLabelText('GitHub URL')).toBeTruthy();
  });

  it('says it is not available with no engine, and links back to chat', async () => {
    api.capabilities.mockResolvedValue({ available: false, engine: 'none' });
    renderPage();
    expect(await screen.findByText('The coding workspace is not available yet')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Back to chat' }).getAttribute('href')).toBe('/ai-chat');
    expect(api.listProjects).not.toHaveBeenCalled();
  });

  it('lists projects with a safe repo link and the branch, and notes truncation', async () => {
    api.listProjects.mockResolvedValue({ results: [project(1, 'api')], truncated: true });
    renderPage();
    const link = await screen.findByRole('link', { name: 'https://github.com/octo/api' });
    expect(link.getAttribute('target')).toBe('_blank');
    expect(link.getAttribute('rel')).toBe('noopener noreferrer');
    expect(screen.getByText('Default branch: main')).toBeTruthy();
    expect(screen.getByText(/There are more that are not listed/)).toBeTruthy();
  });

  it('retries a failed project list', async () => {
    api.listProjects.mockRejectedValueOnce(new Error('down'));
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('No projects yet')).toBeTruthy();
  });

  it('refuses a non-GitHub address without calling the server', async () => {
    renderPage();
    await submit('https://gitlab.com/octo/api');
    expect(screen.getByRole('alert').textContent).toMatch(/GitHub address/);
    expect(api.createProject).not.toHaveBeenCalled();
  });

  it('adds the new project to the list and clears the form', async () => {
    api.createProject.mockImplementation(async () => {
      api.listProjects.mockResolvedValue({ results: [project(2, 'web')], truncated: false });
      return project(2, 'web');
    });
    renderPage();
    await submit('https://github.com/octo/web', 'web');
    expect(await screen.findByRole('link', { name: 'https://github.com/octo/web' })).toBeTruthy();
    expect(api.createProject).toHaveBeenCalledWith({ repo_url: 'https://github.com/octo/web', name: 'web' });
    await waitFor(() => expect(urlInput().value).toBe(''));
    expect(nameInput().value).toBe('');
  });

  it('keeps the input and links to Connections when a token is needed (400)', async () => {
    const error = 'GitHub could not find this repository. If it is private, connect a GitHub token in Connections first.';
    api.createProject.mockRejectedValue(httpError(400, { error }));
    renderPage();
    await submit('https://github.com/octo/secret', 'mine');
    expect((await screen.findByRole('alert')).textContent).toContain(error);
    expect(screen.getByRole('link', { name: 'Open Connections' }).getAttribute('href')).toBe('/connections');
    expect(urlInput().value).toBe('https://github.com/octo/secret');
    expect(nameInput().value).toBe('mine');
  });

  it('shows the throttle message on a 429', async () => {
    const detail = 'Request was throttled. Expected available in 1200 seconds.';
    api.createProject.mockRejectedValue(httpError(429, { detail }));
    renderPage();
    await submit('https://github.com/octo/api');
    expect((await screen.findByRole('alert')).textContent).toBe(detail);
    expect(screen.queryByRole('link', { name: 'Open Connections' })).toBeNull();
  });

  it('shows the error and the detail on a 502', async () => {
    api.createProject.mockRejectedValue(
      httpError(502, { error: 'The repository could not be cloned.', detail: 'fatal: early EOF' }),
    );
    renderPage();
    await submit('https://github.com/octo/api');
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('The repository could not be cloned.');
    expect(alert.textContent).toContain('fatal: early EOF');
  });

  it('does not show a proxy HTML page as the message', async () => {
    api.createProject.mockRejectedValue(httpError(504, '<html>Gateway Time-out</html>'));
    renderPage();
    await submit('https://github.com/octo/api');
    expect((await screen.findByRole('alert')).textContent).toBe('The repository could not be added. Try again.');
  });

  it('sends one request however often the form is submitted', async () => {
    api.createProject.mockReturnValue(new Promise(() => {}));
    renderPage();
    fireEvent.change(await screen.findByLabelText('GitHub URL'), {
      target: { value: 'https://github.com/octo/api' },
    });
    const form = urlInput().closest('form')!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(await screen.findByText(/This can take a few minutes/)).toBeTruthy();
    fireEvent.submit(form);
    expect((screen.getByRole('button', { name: /Cloning/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(api.createProject).toHaveBeenCalledTimes(1);
  });
});
