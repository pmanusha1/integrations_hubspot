import { useState } from 'react'; 
import { Box, TextField, Button, } from '@mui/material'; 
import axios from 'axios'; 

const endpointMapping = { 
    'Notion': 'notion', 
    'Airtable': 'airtable', 
    'HubSpot': 'hubspot', 
};

export const DataForm = ({ integrationType, credentials }) => {
    const [loadedData, setLoadedData] = useState(null);
    const endpoint = endpointMapping[integrationType];
  
    const handleLoad = async () => {
      try {
        const formData = new FormData();
        formData.append('credentials', JSON.stringify(credentials));
        const url = `http://localhost:8000/integrations/${endpoint}/load`;
        const response = await axios.post(url, formData);
        setLoadedData(response.data);
      } catch (e) {
        alert(e?.response?.data?.detail);
      }
    };
  
    return (
      <Box display="flex" justifyContent="center" alignItems="center" flexDirection="column" width="100%">
        <Button onClick={handleLoad} sx={{ mt: 2 }} variant="contained">
          Load Data
        </Button>
  
        {loadedData && (
          <Box sx={{ mt: 2, width: '100%', maxHeight: "300px", overflowY: "auto" }}>
            {integrationType === "HubSpot" ? (
              loadedData.map(item => {
                const delta = JSON.parse(item.delta);
                return (
                  <Box key={item.id} sx={{ borderBottom: "1px solid #ddd", p: 1 }}>
                    <strong>{delta.firstname} {delta.lastname}</strong><br />
                    Email: {delta.email}<br />
                    Created: {delta.createdate}
                  </Box>
                );
              })
            ) : (
              <pre>{JSON.stringify(loadedData, null, 2)}</pre>
            )}
          </Box>
        )}
  
        {loadedData && (
          <Button
            onClick={() => setLoadedData(null)}
            sx={{ mt: 1 }}
            variant="contained"
          >
            Clear Data
          </Button>
        )}
      </Box>
    );
  };
  