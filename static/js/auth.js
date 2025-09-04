const auth = {
    apiUrl: 'http://localhost:5000',
    
    async login(username, password) {
        try {
            const response = await fetch(`${this.apiUrl}/login`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                body: `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async register(username, password) {
        try {
            const response = await fetch(`${this.apiUrl}/register`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                body: `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async registerFace(username, imageBlob) {
        try {
            const formData = new FormData();
            formData.append('username', username);
            formData.append('image', imageBlob, 'face.jpg');
            
            const response = await fetch(`${this.apiUrl}/register/face`, {
                method: 'POST',
                body: formData
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    },
    
    async loginFace(username, imageBlob) {
        try {
            const formData = new FormData();
            formData.append('username', username);
            formData.append('image', imageBlob, 'face.jpg');
            
            const response = await fetch(`${this.apiUrl}/login/face`, {
                method: 'POST',
                body: formData
            });
            return await response.json();
        } catch (error) {
            return { success: false, message: 'Error de conexión' };
        }
    }
};