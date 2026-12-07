import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { API_BASE_URL } from '../api/baseUrl';
import { apiDocsUrl } from '../utils/apiDocs';

const Footer: React.FC = () => {
  const currentYear = new Date().getFullYear();
  const docsUrl = apiDocsUrl(import.meta.env.DEV, API_BASE_URL);
  const [version, setVersion] = useState<string>('');

  useEffect(() => {
    const fetchVersion = async () => {
      try {
        const response = await axios.get('/api/dashboard/version');
        setVersion(response.data.version);
      } catch (error) {
        console.error('Failed to fetch version:', error);
      }
    };
    fetchVersion();
  }, []);

  return (
    <footer className="footer">
      <div className="footer-content">
        <p>
          Copyright © {currentYear} Delft University of Technology Research Engineering and Infrastructure Team REIT Core Facility (RRID:SCR_028838)
          {version && ` • v${version}`}
        </p>
        <p className="footer-links">
          <a
            href="https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history"
            target="_blank"
            rel="noopener noreferrer"
          >
            GitLab Repository
          </a>
          {docsUrl && (
            <>
              {' • '}
              <a href={docsUrl} target="_blank" rel="noopener noreferrer">
                API Documentation
              </a>
            </>
          )}
        </p>
      </div>
    </footer>
  );
};

export default Footer;
