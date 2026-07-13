const auth = {
    apiUrl: 'http://localhost:5000',

    async blobToDataUrl(blob) {
        return await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onloadend = () => resolve(reader.result);
            reader.onerror = () => reject(new Error('No se pudo leer la imagen'));
            reader.readAsDataURL(blob);
        });
    },
    
    async login(username, password) {
        try {
            const response = await fetch(`${this.apiUrl}/login_page`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    usuario: username,
                    contra: password
                })
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async register(username, password, imageData) {
        try {
            const response = await fetch(`${this.apiUrl}/register`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    usuario: username,
                    contra: password,
                    imageData
                })
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async registerFace(username, password, imageBlob) {
        try {
            const imageData = await this.blobToDataUrl(imageBlob);
            return await this.register(username, password, imageData);
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async loginFace(username, imageBlob) {
        try {
            const imageData = await this.blobToDataUrl(imageBlob);
            const response = await fetch(`${this.apiUrl}/login_page`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    usuario: username || '',
                    facial_login: true,
                    imageData
                })
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    }
};
